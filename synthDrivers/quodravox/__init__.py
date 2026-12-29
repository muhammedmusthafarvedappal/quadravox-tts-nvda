# -*- coding: utf-8 -*-
# Quadravox QV306Mx-TTS synthesizer driver for NVDA.
#
# The engine underneath is a reimplementation of Quadravox's 2001 qvdiphones
# text-to-speech software: a diphone concatenation synthesiser whose dictionary
# (dicodiph.sig) shipped with their QV306M4-TTS module.  See NOTICE.txt.

import array
import os
import queue
import threading

import config
import nvwave
import synthDriverHandler
from synthDriverHandler import SynthDriver as _BaseSynthDriver
from synthDriverHandler import VoiceInfo, synthIndexReached, synthDoneSpeaking
from speech.commands import IndexCommand, BreakCommand, CharacterModeCommand
from logHandler import log
from autoSettingsUtils.driverSetting import NumericDriverSetting

from . import engine
from . import lts

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(ADDON_DIR, 'data')

# rate 50 is the original hardware speed
_RATE_TABLE = [(0, 0.55), (25, 0.78), (50, 1.0), (75, 1.35), (100, 1.9)]


def _rate_factor(rate):
    rate = max(0, min(100, rate))
    for (r0, f0), (r1, f1) in zip(_RATE_TABLE, _RATE_TABLE[1:]):
        if rate <= r1:
            t = (rate - r0) / float(r1 - r0)
            return f0 + t * (f1 - f0)
    return _RATE_TABLE[-1][1]


def _resample(samples, factor):
    """Simple linear-interpolation resampler.  Quadravox has no prosody model,
    so changing the rate changes pitch as well, exactly like playing the
    original 11 kHz recordings faster or slower."""
    if abs(factor - 1.0) < 0.02 or not len(samples):
        return samples
    n = int(len(samples) / factor)
    out = array.array('h', bytes(2 * n))
    last = len(samples) - 1
    pos = 0.0
    for i in range(n):
        i0 = int(pos)
        if i0 >= last:
            out[i] = samples[last]
            pos += factor
            continue
        frac = pos - i0
        out[i] = int(samples[i0] + (samples[i0 + 1] - samples[i0]) * frac)
        pos += factor
    return out


def _scale(samples, gain):
    if gain >= 0.999:
        return samples
    out = array.array('h', bytes(2 * len(samples)))
    for i, v in enumerate(samples):
        out[i] = int(v * gain)
    return out


class SynthDriver(_BaseSynthDriver):
    name = 'quodravox'
    description = 'Quadravox QV306Mx-TTS'

    supportedSettings = (
        _BaseSynthDriver.VoiceSetting(),
        NumericDriverSetting(
            "rate", "&Rate", minVal=0, maxVal=100, defaultVal=50, availableInSettingsRing=True
        ),
        NumericDriverSetting(
            "volume", "&Volume", minVal=0, maxVal=100, defaultVal=100, availableInSettingsRing=True
        ),
    )
    supportedNotifications = (synthDoneSpeaking,)

    @classmethod
    def check(cls):
        return os.path.isfile(os.path.join(DATA_DIR, 'dicodiph.sig'))

    # NVDA reads the settings before the constructor finishes, so the values
    # have to exist on the class.
    _rate = 50
    _volume = 100
    _engine = None
    _player = None
    _pending = 0
    _jobs = None
    _worker = None
    _generation = 0

    def __init__(self):
        super(SynthDriver, self).__init__()
        self._startEngine()

    def _init(self):
        # Older NVDA calls this itself; starting twice does nothing.
        self._startEngine()

    def _startEngine(self):
        if self._engine is not None:
            return
        self._engine = engine.Engine(DATA_DIR)
        self._initPlayer()
        # Synthesis runs on this thread, not NVDA's, so a long sentence never
        # freezes NVDA and a keypress is handled straight away.
        self._jobs = queue.Queue()
        self._worker = threading.Thread(target=self._run, name="quodravox-synth")
        self._worker.daemon = True
        self._worker.start()

    # ---- player --------------------------------------------------------
    def _initPlayer(self):
        device = 'default'
        for section in ('audio', 'speech'):
            try:
                device = config.conf[section]['outputDevice']
                break
            except Exception:
                continue
        kwargs = dict(
            channels=1,
            samplesPerSec=engine.SAMPLE_RATE,
            bitsPerSample=16,
            outputDevice=device,
        )
        for extra in ({'closeWhenIdle': False, 'wantDucking': False}, {}):
            try:
                self._player = nvwave.WavePlayer(**dict(kwargs, **extra))
                return
            except TypeError:
                continue
        self._player = nvwave.WavePlayer(**kwargs)

    # ---- settings ------------------------------------------------------
    def _get_rate(self):
        return self._rate

    def _set_rate(self, value):
        if value is None:
            return
        self._rate = max(0, min(100, int(value)))

    def _get_volume(self):
        return self._volume

    def _set_volume(self, value):
        if value is None:
            return
        self._volume = max(0, min(100, int(value)))

    @classmethod
    def _get_availableVoices(cls):
        return {'default': VoiceInfo('default', 'Quadravox QV306Mx-TTS')}

    def _set_voice(self, voice):
        pass

    def _get_voice(self):
        return 'default'

    @classmethod
    def _get_availableVariants(cls):
        return {}

    # ---- speech --------------------------------------------------------
    def speak(self, speechSequence):
        self._startEngine()
        self._cancelJobs()
        jobs = []
        text = []
        index = None
        for item in speechSequence:
            if isinstance(item, str):
                text.append(item)
            elif isinstance(item, IndexCommand):
                jobs.append(('say', ''.join(text), index))
                text = []
                index = item.index
            elif isinstance(item, BreakCommand):
                jobs.append(('say', ''.join(text), index))
                text = []
                index = None
                jobs.append(('pause', item.time / 1000.0, None))
            elif isinstance(item, CharacterModeCommand):
                continue
        jobs.append(('say', ''.join(text), index))

        spoken = [j for j in jobs if j[0] == 'say' and j[1].strip()]
        self._pending = len(spoken)
        if not self._pending:
            for kind, payload, idx in jobs:
                if kind == 'say' and idx is not None:
                    synthIndexReached.notify(synth=self, index=idx)
            synthDoneSpeaking.notify(synth=self)
            return
        for job in jobs:
            self._jobs.put(job)

    def _cancelJobs(self):
        self._generation += 1
        self._pending = 0
        jobs = self._jobs
        if jobs is not None:
            while True:
                try:
                    jobs.get_nowait()
                except queue.Empty:
                    break

    def _run(self):
        generation = self._generation
        while True:
            try:
                job = self._jobs.get()
            except Exception:
                return
            if job is None:
                return
            kind, payload, index = job
            if generation != self._generation:
                generation = self._generation
            try:
                if kind == 'pause':
                    self._silence(payload)
                else:
                    self._speakText(payload, index)
            except Exception:
                log.error('quodravox: synthesis failed', exc_info=True)
                self._chunkFailed(index)

    def _speakText(self, text, index):
        text = text.strip()
        samples = None
        if text:
            samples = self._engine.synthesize(text)
        if not samples:
            self._chunkFailed(index)
            return
        samples = _scale(samples, self._volume / 100.0)
        samples = _resample(samples, _rate_factor(self._rate))
        self._player.feed(samples.tobytes(), onDone=lambda i=index: self._chunkDone(i))

    def _chunkFailed(self, index):
        if index is not None:
            synthIndexReached.notify(synth=self, index=index)
        if self._pending > 0:
            self._pending -= 1
        if self._pending == 0:
            synthDoneSpeaking.notify(synth=self)

    def _chunkDone(self, index):
        if index is not None:
            synthIndexReached.notify(synth=self, index=index)
        if self._pending > 0:
            self._pending -= 1
        if self._pending == 0:
            synthDoneSpeaking.notify(synth=self)

    def _silence(self, seconds):
        n = int(engine.SAMPLE_RATE * seconds)
        if n > 0:
            self._player.feed(bytes(2 * n))

    def cancel(self):
        self._cancelJobs()
        if self._player:
            self._player.stop()

    def pause(self, switch):
        if not self._player:
            return
        if switch:
            self._player.pause()
        else:
            self._player.resume()

    def resume(self):
        if self._player:
            self._player.resume()

    def terminate(self):
        if self._player:
            self._player.close()
            self._player = None

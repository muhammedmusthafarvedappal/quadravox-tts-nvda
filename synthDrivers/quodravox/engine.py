"""Quadravox diphone synthesis engine.

Diphone dictionary: dicodiph.sig, Quadravox's QV306Mx-TTS dictionary.
  1199 recorded diphones of the 43x43 = 1849 possible phoneme pairs.
  Sample format: 16 bit big-endian, 11025 Hz (qvdiphones writes its output
  as a 11025 Hz 16 bit mono wav).
Synthesis is plain concatenation of the recorded diphone waveforms, which is
exactly what the QV306M4-TTS hardware does: the module can only play stored
segments back to back.  No pitch or duration modification is possible.
"""

import array
import os
import struct

from . import lts

SAMPLE_RATE = 11025
PHONEMES = lts.PHONEMES
SILENCE = lts.SILENCE
N_PHONEMES = 43


class Dictionary:
    def __init__(self, data_dir=None):
        if data_dir is None:
            data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
        self.data_dir = data_dir
        with open(os.path.join(data_dir, 'tables.bin'), 'rb') as f:
            raw = f.read()
        self.table = []
        for i in range(N_PHONEMES * N_PHONEMES):
            off, length = struct.unpack_from('<II', raw, i * 8)
            self.table.append((off, length))
        self._sig = None

    def _load(self):
        if self._sig is None:
            with open(os.path.join(self.data_dir, 'dicodiph.sig'), 'rb') as f:
                self._sig = f.read()
        return self._sig

    def get(self, first, second):
        """Return the samples (array of ints) for the diphone, or None.

        Each recorded diphone carries its own DC offset (the silence diphone
        sits at 0x0d0d, speech diphones average a few thousand below zero), so
        every diphone is centred on zero before it is used.  Without that the
        concatenation thumps at every junction.
        """
        off, length = self.table[first * N_PHONEMES + second]
        if off == 0xFFFFFFFF or not length:
            return None
        sig = self._load()
        start = off * 2
        end = start + length * 2
        a = _swap(sig[start:end])
        if not len(a):
            return a
        if (first, second) == (SILENCE, SILENCE):
            for i in range(len(a)):
                a[i] = 0
            return a
        mean = int(sum(a) / len(a))
        if mean:
            for i in range(len(a)):
                v = a[i] - mean
                if v > 32767:
                    v = 32767
                elif v < -32768:
                    v = -32768
                a[i] = v
        return a

    def has(self, first, second):
        off, length = self.table[first * N_PHONEMES + second]
        return off != 0xFFFFFFFF and bool(length)


def _swap(b):
    """big-endian 16 bit samples -> native (little-endian) sample array"""
    a = array.array('h')
    a.frombytes(bytes(b))
    # the file is big-endian; byteswap on little-endian hosts
    import sys
    if sys.byteorder == 'little':
        a.byteswap()
    return a


class Engine:
    def __init__(self, data_dir=None, translator=None):
        self.dictionary = Dictionary(data_dir)
        self.translator = translator or lts.Translator(
            lts.load_rules(os.path.join(self.dictionary.data_dir, 'rules.json')))

    # ---- text -> samples ------------------------------------------------
    def synthesize(self, text):
        codes = lts.text_to_phonemes(text, self.translator)
        return self.speak_codes(codes)

    def speak_codes(self, codes):
        """Concatenate the diphones for a phoneme code sequence."""
        out = array.array('h')
        if not codes:
            return out
        seq = [SILENCE] + list(codes)
        for a, b in zip(seq, seq[1:]):
            d = self.dictionary.get(a, b)
            if d is not None:
                out.extend(d)
                continue
            # Quadravox's own fallback for a missing pair: fake the transition
            # with a silence in between.
            first = self.dictionary.get(a, SILENCE)
            if first is not None:
                out.extend(first)
            second = self.dictionary.get(SILENCE, b)
            if second is not None:
                out.extend(second)
        return out


def to_wav_bytes(samples, rate=SAMPLE_RATE):
    """16 bit mono wav file bytes."""
    import io
    import wave
    buf = io.BytesIO()
    w = wave.open(buf, 'wb')
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(rate)
    w.writeframes(samples.tobytes())
    w.close()
    return buf.getvalue()

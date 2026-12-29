import os, sys, wave
sys.path.insert(0, '/downloads/work')
from quodravox import lts, engine

tr = lts.Translator()
for w in ['hello', 'quadravox', 'speech', 'the', 'screen', 'reader', 'ahead', 'above', 'computer', 'testing']:
    print(f'{w:12s} -> {tr.word_to_phonemes(w)!r}  qv={lts.tom_to_qv(tr.word_to_phonemes(w))!r}')

eng = engine.Engine('/downloads/work/quodravox/data')
for text in ['hello', 'hello world', 'the quick brown fox', 'Quadravox diphone speech']:
    codes = lts.text_to_phonemes(text, tr)
    names = [lts.PHONEMES[c] for c in codes]
    samples = eng.speak_codes(codes)
    print(f'{text!r}: {len(codes)} phonemes, {len(samples)/11025:.2f}s')
    print('   ', ' '.join(names))
    fn = '/downloads/work/out_%s.wav' % text.replace(' ', '_').replace("'", '')
    with wave.open(fn, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(11025)
        w.writeframes(samples.tobytes())
    print('    ->', fn)

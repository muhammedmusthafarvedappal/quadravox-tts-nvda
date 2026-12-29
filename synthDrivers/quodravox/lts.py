"""Text to phoneme translation for the Quadravox diphone set.

The rule tables and the exception dictionary are extracted from Quadravox's own
t2a.exe (T2A.EXE, shipped with qvdiphones), which is a modified copy of Tom
Jennings' public domain "t2a" text-to-allophone program (1999), itself derived
from John Wasser's PHONEME (1985).  The matching algorithm below is Tom
Jennings' algorithm, reimplemented in Python.

Output is the Quadravox 2-letter phoneme code, which is what qvdiphones.exe
expects in its phonetic window.
"""

import json
import os
import re

PHONEMES = [
    'IY', 'IH', 'EY', 'EH', 'AE', 'UY', 'UH', 'OW', 'AO', 'AA',
    'AX', 'AH', 'AY', 'OY', 'AW', 'ER', 'AR', 'OR',
    '_P', '_T', '_K', '_B', '_D', '_G', '_M', '_N', 'NG', '_F', '_V',
    'TH', 'DH', '_S', '_Z', 'SH', 'ZH', 'CH', '_J', '_H', '_R', '_L',
    '_W', '_Y', '_#',
]
CODE = {name: i for i, name in enumerate(PHONEMES)}
SILENCE = CODE['_#']

# Tom Jennings' phoneme names -> Quadravox codes.  Taken from the translation
# table inside Quadravox's T2A.EXE.
TOM_TO_QV = {
    'IY': 'IY', 'IH': 'IH', 'EY': 'EY', 'EH': 'EH', 'AE': 'AE', 'AA': 'AA',
    'AO': 'AO', 'OW': 'OW', 'UH': 'UH', 'UW': 'UY', 'ER': 'ER', 'AX': 'AX',
    'AH': 'AH', 'AY': 'AY', 'AW': 'AW', 'OY': 'OY',
    'TH': 'TH', 'DH': 'DH', 'SH': 'SH', 'ZH': 'ZH', 'HH': '_H', 'NG': 'NG',
    'CH': 'CH', 'WH': '_W',
    'R1': '_R', 'T1': '_T', 'D1': '_D', 'U1': 'UY', 'G3': '_G', 'RR': '_R',
    'K2': '_K', 'K1': '_K', 'XR': '_R', 'Y1': '_Y', 'R2': '_R', 'N2': '_N',
    'OR': 'OR', 'AR': 'AR', 'YR': '_R', 'G2': '_G', 'EL': 'AX_L', 'B2': '_B',
    'DT': 'DH',
    # pauses: the hardware dictionary has one silence phoneme; long pauses are
    # written as repeated silences, as qvdiphones does for ',' and '.'
    'P1': '', 'P2': '', 'P3': '', 'P4': '_#', 'P5': '_#_#',
    'h': '_H', 'p': '_P', 'b': '_B', 't': '_T', 'd': '_D', 'k': '_K',
    'g': '_G', 'f': '_F', 'v': '_V', 's': '_S', 'z': '_Z', 'm': '_M',
    'n': '_N', 'l': '_L', 'w': '_W', 'y': '_Y', 'r': '_R', 'j': '_J',
}

VOWELS = set('AEIOU')


def load_rules(path=None):
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'rules.json')
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)


class Translator:
    def __init__(self, rules=None):
        self.rules = rules if rules is not None else load_rules()

    # ---- Tom Jennings' context matchers ---------------------------------
    @staticmethod
    def _isvowel(c):
        return c in ('A', 'E', 'I', 'O', 'U')

    @staticmethod
    def _isconsonant(c):
        return c.isupper() and c not in ('A', 'E', 'I', 'O', 'U')

    def _leftmatch(self, pattern, word, pos):
        if not pattern:
            return True
        text = pos
        for pat in reversed(pattern):
            if pat.isalpha() or pat == "'" or pat == ' ':
                if text < 0 or word[text] != pat:
                    return False
                text -= 1
                continue
            if pat == '#':
                if text < 0 or not self._isvowel(word[text]):
                    return False
                text -= 1
                while text >= 0 and self._isvowel(word[text]):
                    text -= 1
            elif pat == ':':
                while text >= 0 and self._isconsonant(word[text]):
                    text -= 1
            elif pat == '^':
                if text < 0 or not self._isconsonant(word[text]):
                    return False
                text -= 1
            elif pat == '.':
                if text < 0 or word[text] not in 'BDVGJLMNRWZ':
                    return False
                text -= 1
            elif pat == '+':
                if text < 0 or word[text] not in 'EIY':
                    return False
                text -= 1
            else:
                return False
        return True

    def _rightmatch(self, pattern, word, pos):
        if not pattern:
            return True
        text = pos
        n = len(word)
        for pat in pattern:
            if pat.isalpha() or pat == "'" or pat == ' ':
                if text >= n or word[text] != pat:
                    return False
                text += 1
                continue
            if pat == '#':
                if text >= n or not self._isvowel(word[text]):
                    return False
                text += 1
                while text < n and self._isvowel(word[text]):
                    text += 1
            elif pat == ':':
                while text < n and self._isconsonant(word[text]):
                    text += 1
            elif pat == '^':
                if text >= n or not self._isconsonant(word[text]):
                    return False
                text += 1
            elif pat == '.':
                if text >= n or word[text] not in 'BDVGJLMNRWZ':
                    return False
                text += 1
            elif pat == '+':
                if text >= n or word[text] not in 'EIY':
                    return False
                text += 1
            elif pat == '%':
                if text < n and word[text] == 'E':
                    text += 1
                    if text < n and word[text] == 'L':
                        text += 1
                        if text < n and word[text] == 'Y':
                            text += 1
                            break
                        text -= 1
                        break
                    elif text < n and word[text] in 'RSD':
                        text += 1
                    break
                elif text < n and word[text] == 'I':
                    text += 1
                    if text < n and word[text] == 'N':
                        text += 1
                        if text < n and word[text] == 'G':
                            text += 1
                            break
                    return False
                else:
                    return False
            else:
                return False
        return True

    def _find_rule(self, word, index, rules):
        for left, match, right, out in rules:
            if not match:
                break
            if word[index:index + len(match)] != match:
                continue
            remainder = index + len(match)
            if not self._leftmatch(left, word, index - 1):
                continue
            if not self._rightmatch(right, word, remainder):
                continue
            return remainder, out
        return index + 1, ''

    def word_to_phonemes(self, word):
        """word: plain upper-case letters (apostrophes allowed)."""
        text = ' ' + word.upper() + ' '
        out = []
        index = 1
        guard = 0
        while index < len(text) - 1 and guard < 200:
            guard += 1
            ch = text[index]
            kind = ord(ch) - ord('A') + 1 if 'A' <= ch <= 'Z' else 0
            rules = self.rules[kind] if kind < len(self.rules) else self.rules[0]
            index, phon = self._find_rule(text, index, rules)
            if phon:
                out.append(phon)
        return ''.join(out)


def tom_to_qv(s):
    """Convert a Tom Jennings phoneme string to Quadravox codes."""
    out = []
    i = 0
    while i < len(s):
        ch = s[i]
        if ch == ' ':
            i += 1
            continue
        if ch.isupper():
            name = s[i:i + 2]
            i += 2
        else:
            name = ch
            i += 1
        code = TOM_TO_QV.get(name)
        if code is None:
            continue
        out.append(code)
    return ''.join(out)


_ONES = ['zero', 'one', 'two', 'three', 'four', 'five', 'six', 'seven',
         'eight', 'nine', 'ten', 'eleven', 'twelve', 'thirteen', 'fourteen',
         'fifteen', 'sixteen', 'seventeen', 'eighteen', 'nineteen']
_TENS = ['', '', 'twenty', 'thirty', 'forty', 'fifty', 'sixty', 'seventy',
         'eighty', 'ninety']


def number_to_words(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ('' if n % 10 == 0 else ' ' + _ONES[n % 10])
    if n < 1000:
        return _ONES[n // 100] + ' hundred' + ('' if n % 100 == 0 else ' ' + number_to_words(n % 100))
    for value, name in ((10 ** 9, 'billion'), (10 ** 6, 'million'), (1000, 'thousand')):
        if n >= value:
            head = number_to_words(n // value) + ' ' + name
            return head if n % value == 0 else head + ' ' + number_to_words(n % value)
    return ' '.join(_ONES[int(d)] for d in str(n))


def split_codes(qv):
    """'AX_HEH_D' -> ['AX', '_H', 'EH', '_D']"""
    return [qv[i:i + 2] for i in range(0, len(qv), 2) if len(qv[i:i + 2]) == 2]


def text_to_phonemes(text, translator=None):
    """Return a list of Quadravox phoneme codes for the given text."""
    tr = translator or Translator()
    codes = []
    # split into tokens of letters, digits, or single punctuation characters
    for m in re.finditer(r"[A-Za-z']+|\d+|[.,;:!?]", text):
        tok = m.group()
        if tok[0].isdigit():
            qv = tom_to_qv(tr.word_to_phonemes(number_to_words(int(tok))))
            codes.extend(CODE[c] for c in split_codes(qv) if c in CODE)
            codes.append(SILENCE)
            continue
        if tok in (',', ';', ':'):
            codes.append(SILENCE)
            continue
        if tok in ('.', '!', '?'):
            codes.extend((SILENCE, SILENCE))
            continue
        word = tok.strip("'")
        if not word:
            continue
        qv = tom_to_qv(tr.word_to_phonemes(word))
        codes.extend(CODE[c] for c in split_codes(qv) if c in CODE)
        codes.append(SILENCE)   # word separator
    # normalise: at most two consecutive silences, none at the very start
    out = []
    for c in codes:
        if c == SILENCE:
            if not out:
                continue
            if out[-1] == SILENCE and len(out) >= 2 and out[-2] == SILENCE:
                continue
        out.append(c)
    return out

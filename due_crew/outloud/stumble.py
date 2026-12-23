"""Was the word said with its weight in the right place? "Metta-PRO-lol" for metoprolol.

The recognizer writes down the word it expected either way, so it can't tell. This says the word to itself both ways, right and
with the weight on each other part, and asks which of them the person's sounds are nearest to, frame by frame, as the recognizer
hears them. Voices differ in the same way from all of them, so what is left is where the weight fell.

Only for one long word said alone, and only when a wrong way is clearly nearer: telling someone who said it right is worse than
letting a stumble go.
"""
from collections import OrderedDict

VOWELS = "AIOWYQiuæɑɔəɛɜɪʊʌᵊᵻɐɒɚa"
FULL = {"ə": "ɑ", "ᵊ": "ɛ", "ᵻ": "ɪ", "ɐ": "æ"}
WEAK = "ɑɛɔʌæO"
CLEAR = -0.03            # how much nearer a wrong way has to be
FRAMES = 400             # four seconds are plenty for a word
RATE = 16000


def syllables(sounds):
    return sum(c in VOWELS for c in sounds)


def wrong_ways(sounds):
    """`sounds` with its weight on each other part instead, the part it left gone weak."""
    if sounds.count("ˈ") != 1:
        return []
    line = sounds.replace("ˌ", "")
    was = sum(c in VOWELS for c in line[:line.index("ˈ")])
    bare = [c for c in line if c != "ˈ"]
    spots = [i for i, c in enumerate(bare) if c in VOWELS]
    second = [sum(c in VOWELS for c in sounds.replace("ˈ", "")[:i]) for i, c in enumerate(sounds.replace("ˈ", "")) if c == "ˌ"]
    out = []
    for k, i in enumerate(spots):
        # The part said nearly as loud anyway isn't a mistake anyone would notice.
        if k == was or k in second:
            continue
        b = list(bare)
        b[i] = FULL.get(b[i], b[i])
        b[spots[was]] = "ə" if b[spots[was]] in WEAK else b[spots[was]]
        out.append("".join(b[:i]) + "ˈ" + "".join(b[i:]))
    return out


class Stumble:
    def __init__(self, voice, ears):
        self.voice, self.ears = voice, ears
        self.kept = OrderedDict()

    def has(self, word, sounds):
        return bool(self.kept.get((word, sounds, self.voice.name)))

    def ready(self, word, sounds):
        """The word said to itself, right and wrong. Takes a second or two: done while the person thinks."""
        key = (word, sounds, self.voice.name)
        if key not in self.kept:
            ways = wrong_ways(sounds) if syllables(sounds) > 2 else []
            self.kept[key] = [self._heard(self._spoken(s)) for s in [sounds, *ways]] if ways else []
            while len(self.kept) > 40:
                self.kept.popitem(last=False)
        return self.kept[key]

    def score(self, word, sounds, audio):
        """Above 0: nearest to the right way. None when it can't tell."""
        known, mine = self.ready(word, sounds), self._heard(audio)
        if not known or mine is None or known[0] is None:
            return None
        far = [_apart(mine, k) for k in known if k is not None]
        return min(far[1:]) - far[0]

    def _spoken(self, sounds):
        import numpy as np
        audio, _ = self.voice.model.create(sounds, voice=self.voice.name, speed=1.0, is_phonemes=True)
        audio = np.asarray(audio).reshape(-1)
        n = int(len(audio) / 1.5)
        return np.interp(np.arange(n) * 1.5, np.arange(len(audio)), audio).astype("float32")

    def _heard(self, audio):
        """The recognizer's own view of a sound, 50 to the second, without what is only this voice or this room."""
        import numpy as np
        loud = np.flatnonzero(np.abs(audio) > 0.08 * np.abs(audio).max())
        if not len(loud):
            return None
        audio = audio[max(0, loud[0] - 800):loud[-1] + 800]
        n = len(audio) // 320
        if not 10 < n < FRAMES // 2:
            return None
        seen = self.ears.model.feature_extractor(np.concatenate([audio, np.zeros(1600, "float32")]))
        seen = np.pad(seen, ((0, 0), (0, max(0, FRAMES - seen.shape[1]))))[:, :FRAMES]
        out = np.array(self.ears.model.encode(seen))[0][:n]
        out = out - out.mean(0)
        return out / np.linalg.norm(out, axis=1, keepdims=True)


def _apart(a, b):
    """How far apart two sayings are, each stretched to fit the other."""
    import numpy as np
    cost = 1 - a @ b.T
    far = np.full((len(a) + 1, len(b) + 1), 1e9)
    far[0, 0] = 0
    for i in range(len(a)):
        for j in range(len(b)):
            far[i + 1, j + 1] = cost[i, j] + min(far[i, j], far[i, j + 1], far[i + 1, j])
    return float(far[-1, -1]) / (len(a) + len(b))

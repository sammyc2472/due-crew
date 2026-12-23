"""Which way a word is said in its sentence, and which words go light. Pure.

"Increased" is one word whatever it does; "increase" is IN-crease when it's a thing and in-CREASE when something does it. The
words around it settle that nearly always: this looks at two each side. `said/two.txt` has the words, in the voice's alphabet.
"""
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
_two = {}
BEFORE_DOING = set("""to can could will would may might must should shall do does did not cannot they we you i it that which who and or then also
often usually typically directly both help helps helped""".split())
BEFORE_THING = set("""a an the this these those of in with by for from on at no any each every some its his her their your my our per what which whose
total net daily marked severe mild sudden rapid further compensatory large small major blood oral topical first second third one two
three most more less least high low acute chronic relative absolute drug alcohol tobacco cocaine opioid steroid is are was were be""".split())
STARTS_THING = set("a an the this these those its their his her your all both each any".split())
THINGY = re.compile(r"(?:ed|al|ic|ive|ous|ary|ent|ant|able|ible|ar|less|ful)$")
# In medicine the other way is the usual one, or the words nearby say which.
NEAR = {
    "tear": (("tˈɪɹ", "eye eyes drain dry lacrimal film production duct ducts gland glands drop drops ph shaped cell cells urine sweat saliva"),
             ("tˈɛɹ", "*")),
    "live": (("lˈIv", "vaccine vaccines attenuated virus viruses birth births donor born"), ),
    "wound": (("wˈund", "*"), ),
    "minute": (("mˈɪnət", "*"), ),
    "bases": (("bˈAsˌiz", "acid acids lung lungs skull"), ),
    "axes": (("ˈæksˌiz", "*"), ),
    "used": (("jˈuzd", "*"), ),
    "excess": (("ˈɛksˌɛs", "*"), ),
    "content": (("kˈɑntˌɛnt", "*"), ),
    "arsenic": (("ˈɑɹsᵊnɪk", "*"), ),
    "sow": (("sˈO", "*"), ),
    "bow": (("bˈO", "*"), ),
    "house": (("hˈWs", "*"), ),
    "affect": (("ˈæfˌɛkt", "flat blunted labile restricted constricted inappropriate flattened"), ("əfˈɛkt", "*")),
}
NEAR["tears"] = tuple((s + "z", w) for s, w in NEAR["tear"])
NEAR["wounds"], NEAR["minutes"] = (("wˈundz", "*"), ), (("mˈɪnəts", "*"), )
NEAR["affects"], NEAR["contents"] = (("əfˈɛkts", "*"), ), (("kˈɑntˌɛnts", "*"), )
METAL = set("poisoning toxicity toxic exposure intoxication level levels paint pipes chelation inhibits blocks".split())


def _load():
    with open(os.path.join(HERE, "said", "two.txt"), encoding="utf-8") as f:
        for line in f:
            if line[0] != "#":
                word, usual, *others = line.split()
                _two[word] = dict([("", usual)] + [o.split("=") for o in others])


def role(ws, i):
    """What word `i` of a sentence does: "VERB", "NOUN", "ADJ", "END" (nothing follows it), or "" when it isn't clear."""
    w, before, after = ws[i], ws[i - 1] if i else "", ws[i + 1] if i + 1 < len(ws) else ""
    many = w.endswith("s") and not w.endswith("ss")
    if not after or after in ".,;:?!":
        end = True
    else:
        end = False
    if w.endswith("ate") or w in ("close", "separate", "present", "absent", "invalid", "perfect"):
        # "Separate the", "to separate", "they separate"; else it's a kind of thing.
        if before in ("to", "can", "will", "may", "should", "must", "would", "could", "not", "does", "do", "which", "that", "they") and not (
                before in ("which", "that", "not") and end):
            return "VERB"
        if (not before or before in ".,;:?!") and after in STARTS_THING:
            return "VERB"
        if before.endswith("s") and before not in ("is", "was", "as", "this", "its", "has") and (after in STARTS_THING or after in ("with", "as", "to")):
            return "VERB"
        return "ADJ"
    if after in STARTS_THING and before not in BEFORE_THING - {"which", "what"}:
        return "VERB"
    if before in ("to", "can", "could", "will", "would", "may", "might", "must", "should", "do", "does", "did", "not", "cannot"):
        return "VERB"
    if after in ("in", "of") and not (before in BEFORE_DOING - {"and", "or", "that", "which"}):
        return "NOUN"
    if before in BEFORE_THING and before not in ("which", "is", "are", "was", "were", "be"):
        return "NOUN"
    if many:
        # "Protamine decreases clotting" does; "sudden decreases" are.
        return "NOUN" if not before or end or THINGY.search(before) and not re.search(r"(?:ment|ant|ent)$", before) else "VERB"
    if before in BEFORE_DOING:
        return "VERB"
    if before.endswith("s") and before not in ("is", "was", "as", "this", "its", "has", "does") and not end:
        return "VERB"         # "Contractions increase pressure"
    if not before or before in ".,;:?!":
        return "VERB" if after in STARTS_THING else "NOUN"
    return "NOUN" if end or THINGY.search(before) else ""


def in_place(ws, i):
    """The sounds of word `i` of `ws` (lower case, punctuation as words of its own) if they depend on where it is."""
    if not _two:
        _load()
    w = ws[i]
    around = set(ws)
    for sound, words in NEAR.get(w, ()):
        if words == "*" or around & set(words.split()):
            return sound
    if w == "lead":
        after, before = ws[i + 1:i + 3], ws[max(0, i - 2):i]
        if METAL & set(after) or set(before) & {"exposure", "ingestion", "levels", "poisoning"} and "to" in before + ["of"] and before[-1:] != ["can"] or (
                before[-1:] in (["by"], ["of"]) and (not after or after[0] in ".,;:?!")):
            return "lˈɛd"
    if w == "close" and ws[i + 1:i + 2] and ws[i + 1] in ("to", "contact", "contacts", "relative", "relatives"):
        return "klˈOs"
    ways = _two.get(w)
    if not ways:
        return None
    if "END" in ways:
        return ways["END"] if i + 1 >= len(ws) or ws[i + 1] in ".,;:?!" else ways[""]
    what = role(ws, i)
    if what == "VERB" and i and ws[i - 1] in ("have", "has", "had", "was", "were", "been"):
        what = "PAST"
    return ways.get(what) or (ways.get("ADJ") if what == "NOUN" and w.endswith("ate") else None) or ways[""]


def small(w, after):
    """The words that change with what follows: `after` is the sounds of the next word ("" at the end of a phrase)."""
    vowel = after.lstrip("ˈˌ")[:1] in tuple("AIOQWYaeiouɑɐɒæɔəɚɛɜɪʊʌᵊᵻ") if after else None
    if w == "a":
        return "ɐ"
    if w == "an":
        return "ɐn"
    if w == "the":
        return "ði" if vowel else "ðə"
    if w == "to":
        return {None: "tu", False: "tə", True: "tʊ"}[vowel]
    return None

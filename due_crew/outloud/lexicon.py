"""How a medical word is said, in the voice model's own sound alphabet. Pure.

Looked up in order: our own list (`said/ours.txt`), then `said/words.txt.gz` (the voice's own dictionary and Wiktionary's), then worked out from its parts, the way a person says a drug they've not met: "-gliptin" and
"-itis" are always said the same. Nothing known: None, and the guesser has it.
"""
import gzip
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
VOWELS = "AIOWYiuæɑɔəɛɜɪʊʌ"
LETTERS = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", (
    "ˈA bˈi sˈi dˈi ˈi ˈɛf ʤˈi ˈAʧ ˈI ʤˈA kˈA ˈɛl ˈɛm ˈɛn ˈO pˈi kjˈu ˈɑɹ ˈɛs tˈi jˈu vˈi dˈʌbəlju ˈɛks wˈI zˈi").split()))

# Openings that keep their sound in front of a word that is known.
OPENINGS = {
    "hyper": "hˌIpəɹ", "hypo": "hˌIpO", "anti": "ˌænti", "non": "nˌɑn", "poly": "pˌɑli", "peri": "pˌɛɹi", "endo": "ˌɛndO", "epi": "ˌɛpi",
    "intra": "ˌɪntɹə", "inter": "ˌɪntəɹ", "extra": "ˌɛkstɹə", "supra": "sˌupɹə", "infra": "ˌɪnfɹə", "retro": "ɹˌɛtɹO", "trans": "tɹænz",
    "para": "pˌæɹə", "sub": "sˌʌb", "post": "pˌOst", "pre": "pɹˌi", "micro": "mˌIkɹO", "macro": "mˌækɹO", "pseudo": "sˌudO", "auto": "ˌɔtO",
    "cardio": "kˌɑɹdiO", "neuro": "nˌʊɹO", "nephro": "nˌɛfɹO", "gastro": "ɡˌæstɹO", "hepato": "həpˌætO", "myelo": "mˌIəlO", "myo": "mˌIO",
    "lympho": "lˌɪmfO", "thrombo": "θɹˌɑmbO", "broncho": "bɹˌɑŋkO", "osteo": "ˌɑstiO", "chondro": "kˌɑndɹO", "cranio": "kɹˌAniO",
    "vaso": "vˌAzO", "angio": "ˌænʤiO", "arterio": "ɑɹtˌɪɹiO", "veno": "vˌinO", "entero": "ˌɛntəɹO", "cholecysto": "kˌOləsˌɪstO",
    "immuno": "ˌɪmjənO", "chemo": "kˌimO", "radio": "ɹˌAdiO", "electro": "ɪlˌɛktɹO", "echo": "ˌɛkO", "hemo": "hˌimO", "erythro": "ɪɹˌɪθɹO",
    "leuko": "lˌukO", "fibro": "fˌIbɹO", "glyco": "ɡlˌIkO", "gluco": "ɡlˌukO", "lipo": "lˌɪpO", "psycho": "sˌIkO", "utero": "jˌuTəɹO",
    "uro": "jˌʊɹO", "pyelo": "pˌIəlO", "spondylo": "spˌɑndəlO", "sterno": "stˌɜɹnO", "costo": "kˌɑstO", "dys": "dˌɪs", "mal": "mˌæl",
    "bi": "bˌI", "tri": "tɹˌI", "uni": "jˌuni", "multi": "mˌʌlti", "mono": "mˌɑnO", "iso": "ˌIsO", "keto": "kˌitO", "methyl": "mˌɛθəl",
    "des": "dˌɛs", "levo": "lˌivO", "dextro": "dˌɛkstɹO", "nor": "nˌɔɹ",
}
# Endings said one way whatever comes before. One with no main stress puts it on the vowel just before ("er-LO-tinib").
ENDINGS = (
    ("gliflozin", "ɡləflˈOzɪn"), ("gliptin", "ɡlˈɪptɪn"), ("glutide", "ɡlˈutˌId"), ("glitazone", "ɡlˈɪtəzˌOn"), ("lizumab", "lˈɪzəmˌæb"),
    ("kinumab", "kˈɪnəmˌæb"), ("ximab", "ksɪmˌæb"), ("zumab", "zəmˌæb"), ("umab", "əmˌæb"), ("citinib", "sˈItɪnˌɪb"), ("tinib", "tɪnˌɪb"),
    ("rafenib", "ɹˈæfənˌɪb"), ("ciclib", "sˈIklɪb"), ("sartan", "sˈɑɹtən"), ("statin", "stˈætən"), ("dipine", "dəpˌin"), ("olol", "əlˌɔl"),
    ("conazole", "kˈOnəzˌOl"), ("nidazole", "nˈIdəzˌOl"), ("prazole", "pɹəzˌOl"), ("cillin", "sˈɪlɪn"), ("cycline", "sˈIklˌin"),
    ("floxacin", "flˈɑksəsɪn"), ("thromycin", "θɹəmˈIsɪn"), ("mycin", "mˈIsɪn"), ("penem", "pˈɛnəm"), ("oxaban", "ˈɑksəbˌæn"),
    ("tegravir", "tˈɛɡɹəvˌɪɹ"), ("buvir", "bjuvˌɪɹ"), ("ciclovir", "sˈIkləvˌɪɹ"), ("triptan", "tɹˈɪptˌæn"), ("setron", "sətɹˌɑn"),
    ("rubicin", "ɹˈubəsɪn"), ("taxel", "tˈæksˌɛl"), ("platin", "plˈætən"), ("dronate", "dɹənˌAt"), ("lukast", "lˈukˌæst"),
    ("thiazide", "θˈIəzˌId"), ("azepam", "ˈæzəpˌæm"), ("azolam", "ˈæzəlˌæm"), ("barbital", "bˈɑɹbətˌɔl"), ("parin", "pˈɛɹən"),
    ("lithiasis", "lɪθˈIəsɪs"), ("iasis", "ˈIəsɪs"), ("sclerosis", "skləɹˈOsɪs"), ("cytosis", "sItˈOsɪs"), ("osis", "ˈOsɪs"),
    ("itis", "ˈITɪs"), ("cytoma", "sItˈOmə"), ("sarcoma", "sɑɹkˈOmə"), ("carcinoma", "kˌɑɹsɪnˈOmə"), ("oma", "ˈOmə"), ("natremia", "nətɹˈimiə"),
    ("kalemia", "kəlˈimiə"), ("calcemia", "kælsˈimiə"), ("glycemia", "ɡlIsˈimiə"), ("volemia", "vəlˈimiə"), ("emia", "ˈimiə"),
    ("uria", "jˈʊɹiə"), ("cytopenia", "sˌItəpˈiniə"), ("penia", "pˈiniə"), ("plasia", "plˈAʒə"), ("algia", "ˈælʤə"), ("plegia", "plˈiʤə"),
    ("phagia", "fˈAʤə"), ("ectomy", "ˈɛktəmi"), ("ostomy", "ˈɑstəmi"), ("otomy", "ˈɑTəmi"), ("oscopy", "ˈɑskəpi"), ("ography", "ˈɑɡɹəfi"),
    ("ology", "ˈɑləʤi"), ("ologist", "ˈɑləʤɪst"), ("opathy", "ˈɑpəθi"), ("ectasis", "ˈɛktəsɪs"), ("megaly", "mˈɛɡəli"), ("genic", "ʤˈɛnɪk"),
    ("genesis", "ʤˈɛnəsɪs"), ("lysis", "ləsɪs"), ("encephaly", "ɛnsˈɛfəli"), ("trophic", "tɹˈOfɪk"), ("cytic", "sˈɪTɪk"), ("blastic", "blˈæstɪk"), ("toxic", "tˈɑksɪk"), ("lytic", "lˈɪTɪk"), ("static", "stˈæTɪk"), ("coccus", "kˈɑkəs"), ("cocci", "kˈɑksˌI"),
    ("bacter", "bˈæktəɹ"), ("kinase", "kˈInˌAs"), ("reductase", "ɹɪdˈʌktˌAs"), ("hydroxylase", "hIdɹˈɑksəlˌAs"),
    ("dehydrogenase", "dˌihIdɹˈɑʤənˌAs"), ("synthase", "sˈɪnθˌAs"),
)


def _load():
    out = {}
    with gzip.open(os.path.join(HERE, "said", "words.txt.gz"), "rt", encoding="utf-8") as f:
        out.update(line.rstrip("\n").split(" ", 1) for line in f if line[0] != "#")
    with open(os.path.join(HERE, "said", "ours.txt"), encoding="utf-8") as f:
        out.update(line.rstrip("\n").split(" ", 1) for line in f if line[0] != "#")
    return out


_words, _common = {}, set()
mine = {}           # the person's own corrections: a word to its sounds


def ordinary(word):
    """A word in its own right, so capitals are only for weight ("NOT", "MOST")."""
    if not _common:
        with open(os.path.join(HERE, "said", "short.txt"), encoding="utf-8") as f:
            _common.update(f.read().split())
    return word in _common


def spell(letters):
    """Letter by letter, the weight on the last."""
    said = [LETTERS[c] for c in letters.upper()]
    return "".join(x.replace("ˈ", "ˌ") for x in said[:-1]) + said[-1]


def known(word):
    if not _words:
        _words.update(_load())
    return _words.get(word)


def more(one):
    """With an s on the end."""
    return one + ("s" if one[-1] in "ptkfθ" else "ᵻz" if one[-1] in "szʃʒʧʤ" else "z")


def say(word, guess):
    """`word` in lower case. `guess`: the guesser, for the part of a word that no rule knows."""
    known("")
    return _words.get(word) or _inflected(word, guess) or (_built(word, guess) if len(word) > 6 else None)


def _inflected(w, guess):
    if len(w) < 4:
        return None
    if w.endswith("s") and not w.endswith(("ss", "is", "us", "as")):
        stem = _words.get(w[:-1]) or (w.endswith("es") and _words.get(w[:-2])) or (w.endswith("ies") and _words.get(w[:-3] + "y"))
        stem = stem or (_built(w[:-1], guess) if len(w) > 7 else None)
        return more(stem) if stem else None
    for end in ("ed", "ing"):
        if w.endswith(end):
            root = w[:-len(end)]
            stem = _words.get(root + "e") or _words.get(root) or (root[-1:] == root[-2:-1] and _words.get(root[:-1])) or (
                root.endswith("i") and _words.get(root[:-1] + "y"))
            if not stem:
                continue
            if stem[-1] == "t" and stem[-2:-1] in tuple(VOWELS) + ("ɹ",):
                stem = stem[:-1] + "T"
            if end == "ing":
                return stem + "ɪŋ"
            return stem + ("t" if stem[-1] in "pkfθʃsʧ" else "ᵻd" if stem[-1] in "tdT" else "d")
    return None


def _built(w, guess):
    for end, sound in ENDINGS:
        if w.endswith(end) and len(w) - len(end) >= 2:
            stem = w[:-len(end)]
            before = (_words.get(stem) or guess(stem)).replace(" ", "")
            before = before.replace("ˈ", "ˌ")
            if "ˈ" not in sound:
                at = max((i for i, c in enumerate(before) if c in VOWELS), default=None)
                if at is None:
                    return None
                before = before[:at].rstrip("ˌ") + "ˈ" + before[at:]
            # Two beats side by side trip over each other.
            before = re.sub(r"ˌ([%s][^%s]*)$" % (VOWELS, VOWELS), r"\1", before) if sound[0] in "ˈ" and before.count("ˌ") > 1 else before
            return before + sound
    for start in sorted(OPENINGS, key=len, reverse=True):
        rest = w[len(start):]
        if w.startswith(start) and len(rest) > 3 and (rest in _words or _inflected(rest, guess)):
            return OPENINGS[start] + (_words.get(rest) or _inflected(rest, guess))
    return None

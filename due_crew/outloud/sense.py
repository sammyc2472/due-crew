"""Does what was said mean the answer? Both are read as a set of ideas, so word order, parts of speech and plain English don't matter:
"inhibits the proton pump" is a "proton pump inhibitor", and "constricts blood vessels" is "vasoconstriction". Pure, and instant: no model.

`said/same.txt` has other names for a thing, `said/alike.txt` words for one idea, and a medical word is taken apart here. What it can
tell for certain is when something is the other way round ("dilates" for "constricts", "B6" for "B12"): that is never asked about."""
import os
import re

try:
    from . import short
except ImportError:      # in the helper, where these files stand alone
    import short

HERE = os.path.dirname(os.path.abspath(__file__))
_table, _first = {}, {}         # a phrase (its words) to its ideas; and the lengths there are for a first word

# Said round an answer and no part of it.
LIGHT = set("um umm uh uhh er ah oh hmm hm mm like so well the a an is it its i think maybe be would you your they them their he she his her patient patients person people get "
            "gets getting go goes going give gives given giving have has had having do does did are was were this that thats these those there because cause causes caused causing "
            "leads lead results result too very really just yeah yep okay ok of in to by with for on at from and or into onto as through via called some something kind sort due "
            "probably guess say want one ones we my me see sees seen when where which who what then than also can could will should might may use used uses using treat treated "
            "against between toward towards type s side answer being".split())
# May be left out, when the rest is there: they name what sort of thing it is.
SOFT = {"disease", "syndrome", "disorder", "condition", "vitamin", "nerve", "artery", "vein", "muscle", "ligament", "gland", "cell", "cells", "therapy", "treatment", "care", "drug", "hormone",
        "enzyme", "protein", "gene", "receptor", "receptors", "test", "sign", "percent", "level", "levels", "approximately", "about", "zone", "zona", "apparatus", "interval", "body", "wave", "waves", "complex", "rate"}
ALWAYS_SOFT = {"disease", "disorder", "vitamin", "percent", "level", "levels", "approximately", "about", "zone", "zona", "care", "hormone", "cell", "cells", "syndrome", "test", "serum", "plasma", "apparatus", "sign", "interval", "body", "wave", "waves", "complex", "rate"}
AGAINST = [set(x.split("|")) for x in (
    "increased|decreased", "increased|absence", "gain|loss", "gain|decreased", "loss|increased", "constrict|dilate", "constrict|relax", "contract|relax", "inhibit|activate", "acute|chronic",
    "anterior|posterior", "left|right", "medial|lateral", "superior|inferior", "dominant|recessive", "positive|negative", "man|woman", "child|adult", "sensation|motor", "systolic|diastolic",
    "sympathetic|parasympathetic", "intrinsic|extrinsic", "direct|indirect", "benign|malignant", "upper|decreased", "increased|lower", "internal|external", "primary|secondary",
    "primary|tertiary", "secondary|tertiary", "dorsal|ventral", "proximal|distal", "afferent|efferent", "pain|painless", "enlarged|small", "make|destroy", "absorb|excrete", "secrete|absorb",
    "true|false", "early|late", "open|closed", "fast|slow", "young|old", "increased|depression", "prolonged|short", "peaked|flat", "hypertrophy|atrophy", "ventricle|atrium", "intracellular|extracellular", "hot|cold", "cortex|medulla", "abduction|adduction", "flexion|extension", "nephrotic|nephritic", "mother|father",
    "artery|vein", "competitive|noncompetitive", "microcytic|macrocytic", "hypotonic|hypertonic", "liver|kidney", "heart|lung", "ulnar|radial", "ulnar|median", "radial|median",
    "aortic|mitral", "aortic|pulmonic", "mitral|tricuspid", "tibial|fibular", "epidural|subdural")]
PAIRS = set().union(*AGAINST)
# Not the same, and near enough to ask.
NEARLY = [set(x.split("|")) for x in ("loss|destroy", "loss|absence", "loss|decreased", "loss|fail", "absence|fail", "absence|decreased", "damage|destroy", "weak|paralysis", "damage|inflammation",
                                      "secrete|make", "bleed|hematoma", "slow|decreased", "fast|increased", "inhibit|obstruction", "tumor|enlarged", "constrict|block", "clot|block")]
# Said with the answer, one of these makes it something else: "insulin resistance" for insulin, "liver damage" for the liver.
TWISTS = {"damage", "fail", "absence", "insensitive", "destroy", "inhibit", "obstruction", "inflammation", "infection", "resection", "clot", "antibody", "loss", "stenosis", "regurgitation", "rupture", "tumor",
          "inappropri", "increased", "decreased"}
PREFIXES = {"ir", "in", "un", "non", "nor", "a", "an", "anti", "pro", "pre", "post", "de", "dys", "hyper", "hypo", "im", "dis", "sub", "supra", "infra", "inter", "intra", "extra", "para", "oxy", "deoxy"}
ROOTS = {"hepat": "liver", "nephr": "kidney", "ren": "kidney", "cardi": "heart", "gastr": "stomach", "enter": "intestine", "neur": "nerve", "my": "muscle", "myos": "muscle", "oste": "bone",
         "arthr": "joint", "dermat": "skin", "derm": "skin", "vas": "vessel", "vascul": "vessel", "ven": "vein", "angi": "vessel", "bronch": "airway", "pneumon": "lung", "pulmon": "lung", "cyst": "bladder", "cholecyst": "gallbladder",
         "append": "appendix", "appendic": "appendix", "pancreat": "pancreas", "splen": "spleen", "thyroid": "thyroid", "thyr": "thyroid", "mening": "meninges", "encephal": "brain", "ot": "ear", "rhin": "nose",
         "pharyng": "throat", "laryng": "larynx", "esophag": "esophagus", "col": "colon", "proct": "rectum", "hyster": "uterus", "endometr": "endometrium", "oophor": "ovary", "orch": "testicle", "orchi": "testicle",
         "mast": "breast", "phleb": "vein", "arter": "artery", "conjunctiv": "conjunctiva", "gingiv": "gum", "cephal": "head", "pericard": "pericardium", "endocard": "endocardium", "myocard": "myocardium",
         "prostat": "prostate", "tonsill": "tonsil", "sinus": "sinus", "tendin": "tendon", "tendon": "tendon", "burs": "bursa", "epididym": "epididymis", "vagin": "vagina", "gloss": "tongue", "peritone": "peritoneum",
         "retin": "retina", "myel": "myelin"}
ENDS = (("itis", "inflammation"), ("algia", "pain"), ("odynia", "pain"), ("megaly", "enlarged"), ("ectomy", "resection"), ("toxicity", "damage"), ("toxic", "damage"), ("pathy", "damage"), ("opathy", "damage"),
        ("constriction", "constrict"), ("constrictor", "constrict"), ("constrictors", "constrict"), ("constricts", "constrict"), ("dilation", "dilate"), ("dilatation", "dilate"), ("dilator", "dilate"),
        ("dilators", "dilate"), ("dilates", "dilate"), ("spasm", "spasm"), ("plegia", "paralysis"))
_TAILS = re.compile(r"(?:izations?|ations?|ibly|ible|ably|able|ating|ated|ates|ate|itions?|ions?|ances?|ancy|ants?|ences?|ency|ents?|ings?|edly|ed|ically|ical|ics?|ally|als?|ary|ory|ive|ives|ously|ous|ly|ies|es|s|y|e|a|um|us)$")


def stem(w):
    """`w` without its ending, when enough is left of it to be sure which word it is."""
    for whole in (w[:-1] if w.endswith("s") else w, w):
        if whole in PAIRS or whole in SOFT:
            return whole
    cut = _TAILS.sub("", w)
    return cut if len(cut) >= 5 else w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def _apart(w):
    """A medical word as the ideas it's built from, or None."""
    count = re.match(r"(eosin|neutr|bas|lymph|mon|leuk)o(philia|cytosis|penia|cytopenia)$", w)
    if count:
        cell = {"lymph": "lymphocyt", "mon": "monocyt", "leuk": "leukocyt"}.get(count[1], count[1] + "ophil")
        return ("decreased" if count[2].endswith("penia") else "increased", cell)
    if w in ("lymphadenopathy", "adenopathy"):
        return ("enlarged", "node")
    for end, idea in ENDS:
        root = w[:-len(end)] if w.endswith(end) else ""
        for r in (root, root[:-1] if root[-1:] in "oi" else ""):
            if r and r in ROOTS:
                return (stem(idea), stem(ROOTS[r]))
    return None


def _load(words):
    _stemmed()
    def lines(name):
        with open(os.path.join(HERE, "said", name), encoding="utf-8") as f:
            for line in f:
                if line[0] != "#" and line.strip():
                    yield [tuple(words(p)) for p in line.split("=")]
    for group in lines("alike.txt"):
        for p in group:
            _table[p] = (stem(group[0][0]),)
    for w in SOFT | LIGHT:
        _table.pop((w,), None) if w in LIGHT else None
    groups = list(lines("same.txt"))
    # Shorthand with one meaning; the rest is the card's to say (short.names).
    for abbr, names in short.known().items():
        if len(names) == 1:
            name, abbr = tuple(words(names[0])), tuple(words(abbr))
            mine = [g for g in groups if name in g]
            for g in mine:
                g.append(abbr)
            if not mine:
                groups.append([name, abbr])
    means = {}
    for group in groups:
        # Its fullest plain name: one that says which way ("low potassium"), else the first.
        plain = next((p for p in group if len(group[0]) == 1 < len(p) and {"increased", "decreased"} & set(p)), group[0])
        ideas = tuple(_ideas(list(plain)))
        for p in group:
            if p and (p not in _table or len(p) > 1):
                means.setdefault(p, set()).add(ideas)
    _table.update({p: next(iter(ideas)) for p, ideas in means.items() if len(ideas) == 1})      # two meanings: neither
    for p in _table:
        if p:
            _first.setdefault(p[0], set()).add(len(p))


def _ideas(ws):
    """Words as ideas: the longest phrase known at each place, else the word taken apart, else its stem."""
    out, i = [], 0
    while i < len(ws):
        for n in sorted(_first.get(ws[i], (1,)), reverse=True):
            got = _table.get(tuple(ws[i:i + n])) if len(ws) >= i + n else None
            if got:
                out += got
                i += n
                break
        else:
            w = ws[i]
            i += 1
            if w not in LIGHT:
                out += _apart(w) or ("a" if w == "lettera" else stem(w),)
    return out


def ideas(text, words):
    """`text`'s ideas, in order. `words`: the judge's own reader. "Not radial" is no radial."""
    if not _table:
        _load(words)
    ws, out = words(text), []
    i = 0
    while i < len(ws):
        if ws[i] in ("not", "isnt", "never") and not any(tuple(ws[i:i + n]) in _table for n in (2, 3)):
            i += 1
            while i < len(ws) and ws[i] in LIGHT:
                i += 1
            i += 1
            continue
        out.append(ws[i])
        i += 1
    return _ideas(out)



def _stemmed():
    """The lists above, as the ideas come out."""
    TWISTS.update([stem(w) for w in TWISTS])
    for pair in [*AGAINST, *NEARLY]:
        pair.update([stem(w) for w in pair])


def _against(a, there):
    """`a` is the answer's, and it isn't there. Is something that rules it out? Another number, the other side of a pair, or it with "ir-" or "nor-"."""
    for b in there:
        if any(a in pair and b in pair for pair in AGAINST):
            return True
        if a[:1].isdigit() and b[:1].isdigit() or len(a) == 1 and len(b) == 1:
            return True
        long, less = (a, b) if len(a) > len(b) else (b, a)
        if len(less) > 3 and long.endswith(less) and long[:-len(less)] in PREFIXES:
            return True
    return False


def _nearly(a, there):
    return any(a in pair and b in pair for pair in NEARLY for b in there)


def _initials(short, full):
    """"RBBB" for a right bundle branch block."""
    if re.search(r"\d", short + full):
        return False
    short, ws = re.sub(r"[^A-Za-z]", "", short), re.findall(r"[A-Za-z]+", full)
    return max(map(len, ws), default=0) > 2 and 2 <= len(short) <= 6 and len(ws) == len(short) and short.lower() == "".join(w[0] for w in ws).lower()


def score(said, answer, words, near, asked="", others=()):
    """1 when every idea of the answer is there, 0.75 when it's worth asking, 0.5 when it's half of it and which half is missing would
    give it away, 0 when it isn't, -1 when it's the other way round or another thing. `near(word)`: how much something they said sounds like it, 0 to 1.
    `others`: the rest of the answer, when this is one part of it."""
    want, there = ideas(answer, words), ideas(said, words)
    # Shorthand that is known for something isn't short for anything that fits it.
    if _initials(said, answer) or _initials(answer, said) and tuple(words(answer)) not in _table:
        return 1
    raw = words(said)
    want = [w for i, w in enumerate(want) if w not in want[:i]]
    if not want or not there:
        return 0
    given = set(ideas(asked, words)) if asked else set()
    soft = {w for w in want if w in ALWAYS_SOFT or w in given and (w not in PAIRS or w in SOFT)}
    if not [w for w in want if w not in soft and w not in SOFT]:
        soft = set()       # there would be nothing left to say
    missing = [w for w in want if w not in there and not (w.isalpha() and len(w) > 3 and w not in raw and near(w) >= 0.9)]
    rest = set().union(*(ideas(x, words) for x in others))
    extra = [b for b in there if b not in want and b not in given and b not in rest]
    if any(_against(w, extra) for w in missing if w not in ALWAYS_SOFT):
        return -1
    lost = [w for w in missing if w not in soft]
    if extra and all(w[0].isdigit() or len(w) == 1 for w in want):
        return -1       # "one day" isn't type one
    if not lost:
        # "Cushing disease" for the syndrome, "radial artery" for the nerve: a different sort of thing is worth asking about.
        return 0.75 if missing and any(b in SOFT for b in extra) or len(extra) < 3 and TWISTS & set(extra) else 1
    close = [w for w in lost if _nearly(w, extra)]
    lost = [w for w in lost if w not in close]
    if not lost:
        return 0.75
    if "absence" in lost and re.search(r"(?i)\bwith\b", said):
        return -1
    had = [w for w in want if (w not in missing or w in close) and w not in SOFT]
    other = [b for b in extra if b not in ALWAYS_SOFT and len(b) > 2]
    if had and not other and {"increased", "decreased", "absence"} & set(lost):
        return 0.5
    if not had or 2 * len(had) < len([w for w in want if w not in SOFT]):
        return -1 if other and max(map(near, lost)) < 0.6 else 0
    if len(lost) == 1 and lost[0] in SOFT:
        return 0.75
    # Something else in its place is another answer. More words than that is someone talking round it.
    return -1 if other and len(other) <= len(lost) + 1 and max(map(near, lost)) < 0.6 else 0.75

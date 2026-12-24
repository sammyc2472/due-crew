"""How a card's words are turned into the voice model's own sounds. Pure.

Medical words come from `lexicon.py`. Abbreviations and units are said the way they're said on a ward: "SIADH" by its letters,
"mg/dL" in full. How the words of a sentence lean on each other is `emphasis.py`'s. The model's usual guesser only gets a word
that nothing here knows.
"""
import re

import emphasis
import lexicon

# Said as a word, or not as written. Everything else in capitals goes letter by letter, unless it's an ordinary word.
CAPS = {
    "ACE": "ˈAs", "ARB": "ˈɑɹb", "NSAID": "ˈɛnsˌAd", "GERD": "ɡˈɜɹd", "CABG": "kˈæbɪʤ", "ANCA": "ˈæŋkə", "AIDS": "ˈAdz", "STEMI": "stˈɛmi",
    "NSTEMI": "ˈɛn stˌɛmi", "MRSA": "mˈɜɹsə", "HELLP": "hˈɛlp", "TORCH": "tˈɔɹʧ", "CREST": "kɹˈɛst", "SCID": "skˈɪd", "MELAS": "mˈilˌæs",
    "GABA": "ɡˈæbə", "CPAP": "sˈi pˌæp", "PEEP": "pˈip", "SERM": "sˈɜɹm", "RAS": "ɹˈæs", "RAAS": "ɹˈæs", "KRAS": "kˈA ɹˌæs", "BRAF": "bˈi ɹˌæf",
    "JAK": "ʤˈæk", "STAT": "stˈæt", "PARP": "pˈɑɹp", "GLUT": "ɡlˈut", "COX": "kˈɑks", "MELD": "mˈɛld", "REM": "ɹˈɛm", "COVID": "kˈOvˌɪd",
    "SARS": "sˈɑɹz", "ELISA": "əlˈIzə", "TIPS": "tˈɪps", "HEENT": "hˈint", "LASIK": "lˈAsɪk", "BAX": "bˈæks", "FISH": "fˈɪʃ", "WAGR": "wˈæɡəɹ",
    "ARDS": "ˈɑɹdz", "HER": "hˈɜɹ", "SNARE": "snˈɛɹ", "DRESS": "dɹˈɛs", "CHARGE": "ʧˈɑɹʤ", "VACTERL": "vˈæktəɹl", "SALT": "sˈɔlt",
}
AS_LETTERS = set("CAD PAD PE PAN LAD RAD HIT FAP CAP TEN MEN TIA MI AS AR MR IV IM ID ED OR ER PT PA AP RA MS GI GU CF CO LP PR HR IT UC PID SAH "
                 "HUS TOF DI AT CLL AMA SLE BUN AST ALT HIV".split()) - {"AS", "OR", "IT", "AT"}
MIXED = {
    "mRNA": "ˌɛm ˌɑɹ ˌɛn ˈA", "tRNA": "tˌi ˌɑɹ ˌɛn ˈA", "rRNA": "ˌɑɹ ˌɑɹ ˌɛn ˈA", "cAMP": "sˈIklɪk ˌA ˌɛm pˈi", "cGMP": "sˈIklɪk ʤˌi ˌɛm pˈi",
    "mTOR": "ˈɛm tˌɔɹ", "PaO2": "pˌi ˌA ˌO tˈu", "PaCO2": "pˌi ˌA sˌi ˌO tˈu", "SpO2": "ˌɛs pˌi ˌO tˈu", "FiO2": "ˌɛf ˌI ˌO tˈu",
    "ATPase": "ˌA tˌi pˈi ˌAs", "HbA1c": "hˈiməɡlˌObən ˌA wˌʌn sˈi", "PhD": "pˌi ˌAʧ dˈi", "Dre": "dɹˈA", "Tx": "tɹˈitmənt", "Dx": "dˌIəɡnˈOsɪs",
    "Sx": "sˈɪmptəmz", "Hx": "hˈɪstəɹi", "Rx": "ˌɑɹ ˈɛks",
}
ROMAN = {"I": "one", "II": "two", "III": "three", "IV": "four", "V": "five", "VI": "six", "VII": "seven", "VIII": "eight", "IX": "nine",
         "X": "ten", "XI": "eleven", "XII": "twelve", "XIII": "thirteen"}
NUMBERED = r"(?i:types?|stages?|grades?|class|factors?|phases?|leads?|cranial nerves?|CN|nerves?|collagen|complex|MEN|HLA|angiotensin|RTA|layers?|level|zone|category)"
UNIT = {"mg": "milligrams", "mcg": "micrograms", "µg": "micrograms", "g": "grams", "kg": "kilograms", "ng": "nanograms", "pg": "picograms",
        "mEq": "milliequivalents", "mmol": "millimoles", "mL": "milliliters", "L": "liters", "U": "units", "IU": "international units",
        "mm": "millimeters", "cm": "centimeters", "mOsm": "milliosmoles", "h": "hours", "hr": "hours", "min": "minutes"}
PER = {"dL": "deciliter", "L": "liter", "mL": "milliliter", "kg": "kilogram", "day": "day", "d": "day", "h": "hour", "hr": "hour", "min": "minute",
       "mm3": "cubic millimeter", "mm³": "cubic millimeter", "µL": "microliter", "g": "gram", "m2": "square meter"}
ION = {"Na": "sodium", "K": "potassium", "Ca": "calcium", "Mg": "magnesium", "Cl": "chloride", "HCO3": "bicarbonate"}
_UNITS = "|".join(sorted(UNIT, key=len, reverse=True))
_PERS = "|".join(sorted(PER, key=len, reverse=True))
_TIME = "(?:seconds?|minutes?|hours?|days?|weeks?|months?|years?)"
# What nobody says as it's typed. Letter for letter they're noise ("c slash o"), and each has one meaning before a word.
_TYPED = {"c/o": "complaining of", "d/t": "due to", "r/t": "related to", "h/o": "history of", "r/o": "rule out", "f/u": "follow up", "w/u": "workup",
          "p/w": "presenting with", "a/w": "associated with", "c/w": "consistent with", "b/l": "bilateral", "n/v": "nausea and vomiting", "n/v/d": "nausea, vomiting and diarrhea",
          "s/s": "signs and symptoms", "s/sx": "signs and symptoms", "w/in": "within", "w/wo": "with or without", "w/w/o": "with or without", "n/a": "not applicable",
          "i/o": "ins and outs", "s/he": "he or she", "(s)he": "he or she", "and/or": "and or", "+/-": "plus or minus",
          "hx": "history", "pmh": "past medical history", "fhx": "family history", "dx": "diagnosis", "ddx": "differential", "sx": "symptoms", "tx": "treatment", "pt": "patient", "pts": "patients",
          "fxn": "function", "rxn": "reaction", "rxns": "reactions", "abx": "antibiotics", "dz": "disease", "bx": "biopsy", "incr": "increased", "decr": "decreased", "abnl": "abnormal",
          "nl": "normal", "approx": "approximately", "esp": "especially", "assoc": "associated", "avg": "average", "preg": "pregnancy", "2/2": "secondary to", "yrs": "years", "wks": "weeks",
          "mos": "months", "hrs": "hours", "mins": "minutes", "secs": "seconds", "2ndary": "secondary", "btw": "between", "b/w": "between", "thru": "through", "tho": "though"}
_KEEP_CAPS = {"pt", "pts", "nl", "btw", "mos", "tx", "dx", "sx", "hx", "pmh", "fhx", "bx", "esp", "avg"}      # "PT" is physical therapy, or a clotting time
_TYPED_RE = re.compile(r"(?<![\w/(.-])(\(s\)he|" + "|".join(sorted((re.escape(k) for k in _TYPED if k[0] != "("), key=len, reverse=True)) + r")\.?(?![\w/-])", re.I)
_TIMES = {"d": "days", "wk": "weeks", "mo": "months", "yr": "years", "h": "hours", "hr": "hours"}


def _typed(m):
    w = m[1].lower()
    if w == "2/2":
        # Secondary to, between two words. On its own, or after a number, it's what it says.
        before, after = m.string[:m.start()].rstrip(), m.string[m.end():]
        return _TYPED[w] if before[-1:].isalpha() and re.match(r" [A-Za-z]", after) else m[0]
    if w in _KEEP_CAPS and m[1].isupper() or m[1].isupper() and len(w) > 2 and "/" not in w and w not in _TYPED:
        return m[0]
    stop = "." if m[0].endswith(".") and re.match(r"\s*$|\s+[A-Z][a-z]", m.string[m.end():]) else ""
    said = _TYPED[w]
    return (said[0].upper() + said[1:] if m[1][0].isupper() and not m[1].isupper() else said) + stop


def _article(m):
    """"a(n)": the one that goes with what comes next, as anyone reading it would."""
    after = re.match(r"[\s\"'“(\[]*([A-Za-z0-9]+)", m.string[m.end():])
    an = bool(after) and _vowel(after[1])
    return ("A" if m[0][0] == "A" else "a") + ("n" if an else "")


def _vowel(w):
    """It starts with a vowel when said: "an hour", "an MRI", "a unit"."""
    low = w.lower()
    if w[0].isdigit():
        return w[0] == "8" or w in ("11", "18")
    if len(w) > 1 and w.isupper() and w not in CAPS or len(w) == 1:
        return w[0].upper() in "AEFHILMNORSX"
    if re.match(r"(?:hour|honest|heir|honor)", low):
        return True
    return low[0] in "aeiou" and not re.match(r"(?:uni(?!n)|use|usu|uti|ur[aei]|ure|eu|ewe|one\b|once|ubi)", low)


def _maybe(text):
    """The letters someone put in brackets so one line would fit either case: "the drug(s)", "convert(s)", "physiologic(al)"."""
    text = re.sub(r"\b[Aa]\(n\)", _article, text)
    many = [False]

    def one(m):
        word, end = m[1], m[2]
        if end not in ("s", "es"):
            return word + end
        # "The enzyme(s) convert(s)": many of the first, so none on the verb after it.
        before = m.string[:m.start()].split()[-1:]
        if many[0] and before and before[0].endswith(("(s)", "(es)")) or word.lower() == "do" and many[0]:
            return word
        many[0] = True
        return word + end
    text = re.sub(r"\b([A-Za-z]{2,})\((s|es|al|ic|ed|d|ing|ly|ies|ia|e|y|ar|ous)\)", one, text)
    text = re.sub(r"\bis/are\b", "are" if many[0] else "is or are", text)
    return re.sub(r"\bare/is\b", "are" if many[0] else "are or is", text)


PARTS = {"1/2": "one half", "1/3": "one third", "2/3": "two thirds", "1/4": "one quarter", "3/4": "three quarters"}
IN_FULL = (
    (r"\bmmHg\b|\bmm Hg\b", "millimeters of mercury"),
    (r"\bmu (g|L)\b", lambda m: "µ" + m[1]),
    (rf"(?<![\w/])({_UNITS})/({_PERS})(?![\w/])", lambda m: f"{UNIT[m[1]]} per {PER[m[2]]}"),
    (rf"(?<=\d)( ?)({_UNITS})(?![\w/])", lambda m: " " + UNIT[m[2]]),
    (r"\b(Na|K|Ca|Mg|Cl|HCO3)(?:2?[+⁺]{1,2}|²⁺|[-–⁻](?!\w))", lambda m: ION[m[1]]),
    (r"\b(Fe|Cu)([1-4])\+", lambda m: {"Fe": "iron", "Cu": "copper"}[m[1]] + f" {m[2]} plus"), (r"\bZn2\+", "zinc"),
    (r"\bNa(?= ?(?:of |[<>=]? ?1[1-7]\d\b))", "sodium"), (r"\bK(?= ?(?:of |[<>=]? ?\d\.\d))", "potassium"),
    # A pump or a pair is said straight through: "sodium potassium", "T3 T4", "AST ALT". Between words a slash is "or" (below).
    (r"\b(sodium|potassium|calcium|magnesium|chloride|bicarbonate)/(?=(?:sodium|potassium|calcium|magnesium|chloride|bicarbonate)\b)", r"\1 "),
    (r"\b([CTLS]\d{1,2})/(?=[CTLS]\d)", r"\1 "), (r"\b([A-Z][A-Z\d]{0,5})/(?=[A-Z][A-Z\d]{0,5}\b(?!/?[a-z]))", r"\1 "),
    # 5' and 3', and the way from one to the other
    (r"\b([35])['’′] ?(?:[-–]|to) ?(?=[35]['’′])", r"\1 prime to "), (r"\b([35])['’′](?!\w)", r"\1 prime"),
    (r"(?<!\w)#(?=\d)", "number "), (r"°C\b", " degrees Celsius"), (r"°F\b", " degrees Fahrenheit"), (r"\bdegrees C\b", "degrees Celsius"), (r"\bdegrees F\b", "degrees Fahrenheit"),
    (r"\bds(?=[DR]NA)", "double stranded "), (r"\bss(?=[DR]NA)", "single stranded "), (r"\bAbs\b", "antibodies"), (r"\bAb\b", "antibody"),
    (r"\bq ?(\d+) ?h(?:rs?|ours?)?\b", r"every \1 hours"), (r"\bq ?(\d+) ?(?:min)\b", r"every \1 minutes"), (r"\bqhs\b", "at bedtime"), (r"\bqd\b", "daily"),
    (r"(?<=\w )[x×] ?(\d+)(?:[-–](\d+))? ?(days?|weeks?|months?|years?|hours?|hr|wk|mo|yr|d|h)\b", lambda m: f"for {m[1]}{' to ' + m[2] if m[2] else ''} {_TIMES.get(m[3], m[3])}"),
    (r"(?<=[a-z] )[x×] ?(\d+)\b", r"times \1"), (r"(?<=\d)(st|nd|rd|th) gen\.?(?!\w)", r"\1 generation"),
    (r"(\d+) ?[-–]? ?y\.? ?o\.?(?!\w)", r"\1 year old"), (r"\b(\d+) ?y/o\b", r"\1 year old"), (r"\bb\.?i\.?d\b\.?", "twice a day"), (r"\bt\.?i\.?d\b\.?", "three times a day"),
    (r"\?\s*\((\d{1,2})(?: (?:things|answers|total))?\)\s*$", r"? \1 of them."),
    (rf"\b({NUMBERED}) ([IVX]+)([ab]?)\b", lambda m: f"{m[1]} {ROMAN[m[2]]}{' ' + m[3].upper() if m[3] else ''}" if m[2] in ROMAN else m[0]),
    (r"\b(II|III|VI|VII|VIII|IX|XI|XII|XIII)\b", lambda m: ROMAN[m[1]]),
    # A dash between two numbers (or two of the same thing) is "to"; before a lone number it's a minus.
    (r"(?<=[\d%]) ?[-–—−] ?(?=\d)", " to "), (r"\b([CTLS]\d{1,2}) ?[-–—] ?(?=[CTLS]\d)", r"\1 to "),
    (rf"\b({_TIME}) ?[-–—] ?(?=\d|{_TIME}\b)", r"\1 to "), (r"\b(mild|moderate|low|early|small) ?[-–—] ?(?=moderate|severe|late|medium|large)", r"\1 to "),
    (r"(?:(?<=[\s(])|^)[-−–](?=\.?\d)", "minus "),
    (r"\b(\d+):(\d+)\b(?! ?[ap]\.?m)", r"\1 to \2"),
    (r"(?<![\d/])([123])/([234])(?![\d/])", lambda m: PARTS.get(m[0]) or f"{m[1]} over {m[2]}"), (r"(?<=\d) ?/ ?(?=\d)", " over "),
    (r"(?<=[\w)%]) \+ (?=[\w(])", " plus "), (r"(?<![\w.])(\d+)\+(?=[A-Za-z(])", r"\1 plus "),
    (r"<= ?|≤ ?", " at most "), (r">= ?|≥ ?", " at least "), (r"< ?(?=[\d.])| < ", " less than "), (r"> ?(?=[\d.])| > ", " greater than "),
    (r"\bw/o\b", "without"), (r"\bs/p\b", "status post"), (r"\by/o\b|\byo\b", "year old"), (r"\bb/c\b", "because"), (r"(?<!\w)w/(?= ?\w)", "with "),
    (r"\bvs\b\.?", "versus"), (r"\be\.g\.,?", "for example,"), (r"\bi\.e\.,?", "that is,"), (r"(?<=\w)/(?=[A-Za-z])", " or "),
)
_ESPEAK = (("dʒ", "ʤ"), ("tʃ", "ʧ"), ("eɪ", "A"), ("oʊ", "O"), ("aɪ", "I"), ("aʊ", "W"), ("ɔɪ", "Y"), ("ɜːɹ", "ɜɹ"), ("ɚ", "əɹ"),
           ("ɐ", "ə"), ("r", "ɹ"), ("ᵻ", "ɪ"), ("ɾ", "T"), ("ː", ""))
# Bits of a respelling that the guesser would take for letters or other words.
RIMES = {"uh": "ə", "ah": "ɑ", "eh": "ɛ", "ih": "ɪ", "oh": "O", "oo": "u", "ee": "i", "ay": "A", "ey": "A", "eye": "I", "aw": "ɔ", "ow": "W", "oy": "Y", "er": "əɹ",
         "ur": "ɜɹ", "yoo": "ju", "yur": "jɜɹ", "ace": "As", "ase": "As", "ize": "Iz", "ine": "In", "een": "in", "shun": "ʃən", "zhun": "ʒən"}
_CAPS = re.compile(r"[A-Z]{2,7}")


LIGHT = set("post pre non anti co re un multi inter intra sub semi well ill long short high low mid over under".split())


def in_full(text, names=None):
    for short, name in (names or {}).items():
        text = re.sub(rf"(?<![\w-]){re.escape(short)}(?![\w-])", name, text)
    text = _maybe(_TYPED_RE.sub(_typed, text))
    for find, put in IN_FULL:
        text = re.sub(find, put, text)
    return text


def _token(w, guess):
    """The sounds of a word that isn't said as it's written, or None."""
    if w.lower() in lexicon.mine:
        return lexicon.mine[w.lower()]
    if w in MIXED:
        return MIXED[w]
    many = w[:-1] if len(w) > 2 and w[-1] == "s" and w[:-1].isupper() else ""
    if many:
        one = _token(many, guess)
        return one and lexicon.more(one)
    if re.fullmatch(r"Ig[AGMED]", w):
        return lexicon.spell(w)
    if _CAPS.fullmatch(w):
        if w in CAPS:
            return CAPS[w]
        if w in AS_LETTERS or not lexicon.ordinary(w.lower()):
            return lexicon.spell(w)
    m = re.fullmatch(r"([A-Za-z]{1,5}?)(\d+)([A-Za-z]?)", w)
    if m:
        first = CAPS.get(m[1]) or (lexicon.spell(m[1]) if m[1].isupper() or len(m[1]) == 1 else _token(m[1], guess) or word(m[1], guess))
        return " ".join(filter(None, (first, number(m[2]), m[3] and lexicon.spell(m[3]))))
    if len(w) == 1 and w not in "aAI":
        return lexicon.spell(w)
    return None


_ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen "
         "nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()


def _count(n):
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10 - 2] + (" " + _ONES[n % 10] if n % 10 else "")
    for size, name in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"), (100, "hundred")):
        if n >= size:
            return _count(n // size) + " " + name + (" " + _count(n % size) if n % size else "")


def number(n):
    """"14", "7.35", "1,000": its sounds."""
    n = n.replace(",", "")
    whole, _, part = n.partition(".")
    if len(whole) > 12:
        ws = [_ONES[int(c)] for c in whole]
    else:
        ws = _count(int(whole or 0)).split()
    if part:
        ws += ["point"] + [_ONES[int(c)] for c in part]
    return " ".join(lexicon.say(w, None) for w in ws)


def word(w, guess):
    """One ordinary word, by the dictionary, its parts, or the guesser."""
    low = w.lower()
    if low in lexicon.mine:
        return lexicon.mine[low]
    if low.endswith("'s") or low.endswith("s'"):
        whole = lexicon.known(low)
        return whole or lexicon.more(word(w[:-2] if low.endswith("'s") else w[:-1], guess)) if low.endswith("'s") else word(w[:-1], guess)
    one = lexicon.say(low, lambda t: _read(t, guess)) or _read(low, guess)
    # One main beat a word: the last, where the guesser gives two.
    return one[:one.rfind("ˈ")].replace("ˈ", "ˌ") + one[one.rfind("ˈ"):] if one.count("ˈ") > 1 and " " not in one else one


def _read(t, guess):
    """The guesser's reading, in the voice model's alphabet."""
    said = guess(t)
    for a, b in _ESPEAK:
        said = said.replace(a, b)
    return said.strip()


def respelled(like, guess):
    """The sounds of a word a person has written the way it's said: "YUR-ee-ace", the loud part in capitals."""
    parts = [p for p in re.split(r"[^A-Za-z']+", like) if p]
    if len(parts) == 1:
        return _read(parts[0].lower(), guess)
    loud = [p.isupper() and (len(p) > 1 or len(parts) < 3) for p in parts]
    out = ""
    for p, strong in zip(parts, loud if any(loud) else [i == 0 for i in range(len(parts))]):
        one = RIMES.get(p.lower()) or _read(p.lower(), guess)
        one = re.sub("[ˈˌ ]", "", one)
        at = next((i for i, c in enumerate(one) if c in lexicon.VOWELS), 0)
        out += one[:at] + ("ˈ" if strong else "") + one[at:]
    return out


_LETTERS = {"A": "ay", "I": "eye", "O": "oh", "W": "ow", "Y": "oy", "Q": "oh", "i": "ee", "u": "oo", "æ": "a", "ɑ": "ah", "ɒ": "ah", "ɔ": "aw", "ə": "uh",
            "ᵊ": "uh", "ʌ": "uh", "ɐ": "uh", "ɛ": "eh", "ɜ": "u", "ɪ": "i", "ᵻ": "i", "ʊ": "uu", "ʤ": "j", "ʧ": "ch", "ʃ": "sh", "ʒ": "zh", "θ": "th", "ð": "th",
            "ŋ": "ng", "ɹ": "r", "ɡ": "g", "j": "y", "T": "t", "ɾ": "t"}
_STARTS = set("pɹ bɹ tɹ dɹ kɹ ɡɹ fɹ θɹ pl bl kl ɡl fl sl sp st sk sm sn sw tw kw kj bj pj fj mj hj vj spɹ stɹ skɹ skw spl".split())


def shown(sounds):
    """A word's sounds for a person to read: "muh-TOH-pruh-lawl". The other way round from `respelled`."""
    line, loud = sounds.replace("ˌ", ""), -1
    if "ˈ" in line:
        loud = sum(c in lexicon.VOWELS for c in line[:line.index("ˈ")])
    line = line.replace("ˈ", "")
    at = [i for i, c in enumerate(line) if c in lexicon.VOWELS]
    if not at:
        return ""
    cuts = [0]
    for a, b in zip(at, at[1:]):
        c = b
        while c - 1 > a and (c == b and line[c - 1] != "ŋ" or line[c - 1:b] in _STARTS):
            c -= 1
        cuts.append(c)
    out = []
    for i, (a, b) in enumerate(zip(cuts, cuts[1:] + [len(line)])):
        said = "".join("y" if c == "I" and k else _LETTERS.get(c, c) for k, c in enumerate(line[a:b]))
        out.append(said.upper() if i == loud else said)
    return "-".join(out)


_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?(?:st|nd|rd|th)?(?![A-Za-z\d])|\.\d+|[A-Za-z][A-Za-z0-9]*(?:'[A-Za-z]+)?|\d+|[^\w\s]|\s+")
_ORDINAL = {"1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth", "6th": "sixth", "7th": "seventh", "8th": "eighth",
            "9th": "ninth", "10th": "tenth", "11th": "eleventh", "12th": "twelfth", "20th": "twentieth"}


def phonemes(text, guess, lean=(), names=None):
    """`guess(word)`: the model's own reading of a word nothing else knows. `lean`: words that carry the sentence: what comes
    after them is old news and goes lighter, which is how a person does it. `names`: this card's abbreviations, in full."""
    found = [m for x in lean if x for m in [re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", text, re.I)] if m]
    if found:
        at = max(m.end() for m in found)
        a, b = phonemes(text[:at], guess, names=names), phonemes(text[at:], guess, names=names)
        return a + (" " if text[at:at + 1].isspace() else "") + b.replace("ˌ", "").replace("ˈ", "ˌ")
    toks = _TOKEN.findall(in_full(text.replace("’", "'"), names))
    # The sentence as the emphasis rules read it: words and stops, no spaces.
    ws, at = [], {}
    for i, t in enumerate(toks):
        if t[0].isalnum() or t in ".,;:?!":
            at[i] = len(ws)
            ws.append(t.lower())
    said = [None] * len(toks)
    after = ""
    for i in range(len(toks) - 1, -1, -1):
        t = toks[i]
        if t.isspace():
            said[i] = " "
            continue
        if not t[0].isalnum() and not (t[0] == "." and len(t) > 1):
            said[i] = t if t in ";:,.!?—…\"()" else "—" if t in "–" and toks[i - 1:i] == [" "] else ""
            after = "" if t in ".,;:?!" else after
            continue
        if t in _ORDINAL:
            one = lexicon.say(_ORDINAL[t], guess)
        elif t[0].isdigit() or t[0] == ".":
            one = number(re.match(r"[\d,]*(?:\.\d+)?", t)[0]) + ("θ" if t.endswith("th") else "")
        else:
            letter = t == "A" and i and not (i > 1 and toks[i - 2] in ".?!:" or i == 0)
            one = _token(t, guess) or (lexicon.spell("A") if letter else None)
            if not one and t.isupper() and len(t) > 1:
                one = word(t, guess).replace("ˌ", "ˈ", 1)      # in capitals for weight: "NOT"
            one = one or emphasis.small(t.lower(), after) or (emphasis.in_place(ws, at[i]) if i in at else None) or word(t, guess)
        said[i] = one
        after = one
    # Two parts of one word ("beta-blocker", "post-MI") share one weight: the second's, if it's letters, else the first's.
    for i in range(1, len(toks) - 1):
        if toks[i] == "-" and toks[i - 1][0].isalpha() and toks[i + 1][0].isalpha():
            light = i - 1 if len(toks[i - 1]) == 1 or toks[i + 1].isupper() or toks[i - 1].lower() in LIGHT else i + 1
            said[light] = said[light].replace("ˌ", "").replace("ˈ", "ˌ")
            if len(toks[i - 1]) > 1:
                said[i] = " " if toks[i + 1].isupper() else ""
            else:
                said[i] = " "
    return re.sub(r"\s+", " ", "".join(said)).strip()

"""How Pip says words the voice gets wrong, in the voice model's own sound alphabet. Pure.

Left alone the model guesses at drug names, and some guesses are bad. A key in lower case matches any case; one with a
capital matches only as written ("ACE", never "ace").
"""
import re

SAID = {
    "isoniazid": "ˌIsənˈIəzɪd", "amiodarone": "ˌæmiˈOdəɹˌOn", "ethosuximide": "ˌɛθOsˈʌksɪmˌId", "protamine": "pɹˈOTəmˌin",
    "bradykinin": "bɹˌædikˈInɪn", "rifampin": "ɹɪfˈæmpɪn", "levothyroxine": "lˌivOθIɹˈɑksˌin",
    "bisphosphonates": "bɪsfˈɑsfənˌAts", "humerus": "hjˈuməɹəs", "warfarin": "wˈɔɹfəɹɪn", "heparin": "hˈɛpəɹɪn",
    "ventricular": "vɛntɹˈɪkjələɹ", "anaphylaxis": "ˌænəfəlˈæksɪs", "epinephrine": "ˌɛpənˈɛfɹɪn",
    "ethambutol": "ɪθˈæmbjutˌɔl", "pyridoxine": "pˌɪɹədˈɑksin", "acetylcysteine": "ˌæsətəlsˈɪstiˌin",
    "naloxone": "nəlˈɑksˌOn", "flumazenil": "flumˈæzənˌɪl", "atropine": "ˈætɹəpˌin", "pralidoxime": "pɹˌælədˈɑksˌim",
    "fomepizole": "fOmˈɛpəzˌOl", "fluoroquinolones": "flˌɔɹOkwˈɪnəlˌOnz", "propylthiouracil": "pɹˌOpəlθˌIOjˈʊɹəsˌɪl",
    "chloramphenicol": "klˌɔɹæmfˈɛnəkˌɔl", "koilocytes": "kˈYləsˌIts", "intussusception": "ˌɪntəsəsˈɛpʃən",
    "transglutaminase": "tɹˌænzɡlutˈæmənˌAs", "peroneal": "pˌɛɹənˈiəl", "decrescendo": "dˌikɹəʃˈɛndO", "ductus": "dˈʌktəs",
    "arteriosus": "ɑɹtˌɪɹiˈOsəs", "hyperkalemia": "hˌIpəɹkəlˈimiə", "hypokalemia": "hˌIpOkəlˈimiə",
    "hyponatremia": "hˌIpOnətɹˈimiə", "hypernatremia": "hˌIpəɹnətɹˈimiə", "nephrogenic": "nˌɛfɹəʤˈɛnɪk", "celiac": "sˈiliˌæk",
    "glomerulonephritis": "ɡləmˌɛɹjəlOnəfɹˈITəs", "eclampsia": "ɪklˈæmpsiə", "demyelination": "dimˌIələnˈAʃən",
    "insipidus": "ɪnsˈɪpədəs", "organophosphate": "ˌɔɹɡənOfˈɑsfˌAt", "organophosphates": "ˌɔɹɡənOfˈɑsfˌAts",
    "ACE": "ˈAs", "ARBs": "ˈɑɹbz", "ARB": "ˈɑɹb", "NSAIDs": "ˈɛnsˌAdz", "NSAID": "ˈɛnsˌAd", "GERD": "ɡˈɜɹd", "MEN": "ˌɛm ˌi ˈɛn",
    "Dre": "dɹˈA", "Tx": "tɹˈitmənt", "Dx": "dˌIəɡnˈOsɪs", "Sx": "sˈɪmptəmz", "Hx": "hˈɪstəɹi",
}
_ESPEAK = (("dʒ", "ʤ"), ("tʃ", "ʧ"), ("eɪ", "A"), ("oʊ", "O"), ("aɪ", "I"), ("aʊ", "W"), ("ɔɪ", "Y"), ("ɜːɹ", "ɜɹ"), ("ɚ", "əɹ"),
           ("ɐ", "ə"), ("r", "ɹ"), ("ᵻ", "ɪ"), ("ɾ", "T"), ("ː", ""))
_WORDS = re.compile(r"\b(" + "|".join(sorted(SAID, key=len, reverse=True)) + r")\b", re.I)


def phonemes(text, guess):
    """`guess(text)`: the model's own reading of ordinary words, as espeak writes them."""
    out = ""
    for part in _WORDS.split(text.replace("’", "'")):
        known = SAID.get(part) or (SAID.get(part.lower()) if part.lower() in SAID else None)
        if known:
            out += known
        elif re.search(r"\w", part):
            said = guess(part.strip())
            for a, b in _ESPEAK:
                said = said.replace(a, b)
            out += (" " if part[0].isspace() else "") + said + (" " if part[-1].isspace() else "")
        else:
            out += part
    return re.sub(r" +", " ", out).strip()

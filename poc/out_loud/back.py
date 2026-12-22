"""A question and its answer, said back as one sentence: "Urease converts urea into ammonia." Pure.

Only the shapes that are safe to turn around, word for word from the card. Anything else is None, and is read as it stands.
"""
import re

BE = "is are was were has have had can may must should will would".split()
VERBS = set("""converts causes inhibits activates produces secretes supplies innervates drains catalyzes binds blocks stimulates increases
decreases transports carries contains forms breaks degrades prevents treats reverses acts affects involves presents leads results occurs arises
shows develops makes regulates controls mediates synthesizes metabolizes phosphorylates cleaves encodes connects separates crosses passes runs
travels rises exits enters attaches inserts originates flexes extends abducts adducts rotates lifts elevates depresses opens closes responds requires
uses lacks lowers raises reduces enhances promotes releases stores absorbs reabsorbs excretes filters predisposes confirms diagnoses detects
measures helps protects targets receives gives turns allows maintains triggers initiates terminates removes adds replaces mimics resembles
cause inhibit secrete convert produce increase decrease prevent treat present lead result bind block contain secrete supply cross carry""".split())
# After "is": the thing asked about does it or is it. A noun there would be the sentence's own subject ("What enzyme is lead toxic to?").
DOES = re.compile(r"(?:\w+(?:ed|ing|ly)|deficient|responsible|absent|present|low|high|elevated|positive|negative|common|likely|seen|found|given|"
                  r"known|made|toxic|contraindicated|first|most|more|best|usually|often|typically|not|also|involved|associated|defective|abnormal|"
                  r"mutated|due|heard|be|resistant|sensitive|affected|damaged|injured|used|required|needed|able|to|in|on|at|for)$", re.I)
KIND = set("nerve artery vein muscle syndrome disease virus vitamin hormone enzyme cell cells gene receptor receptors tumor bone ligament drug class test "
           "sign lobe nucleus tract layer valve".split())


def back(question, answer):
    """(the sentence, the part to lean on), or None."""
    q = " ".join(question.split()).strip()
    a = " ".join(answer.split()).strip(" .;,")
    if not a or not q.endswith("?") or q.count("?") > 1 or re.search(r"[.!:;]\s", q) or len(a.split()) > 9:
        return None
    q = q[:-1].strip()
    # What is known first: "In DKA, what ...?"
    lead = re.match(r"^((?:In|On|After|During|With|For|At|Before|From)\b[^,?]*, )(?=(?:what|which)\b)", q, re.I)
    lead, q = (lead[1], q[lead.end():]) if lead else ("", q)
    w = q.split()
    if len(w) < 3 or w[0].lower() not in ("what", "which"):
        return None
    low = [x.lower().strip(",") for x in w]

    def made(before, lean, after):
        said = " ".join(f"{lead}{before} {lean} {after}".split()) + "."
        return said[0].upper() + said[1:], lean

    # "What is the treatment for X?": "The treatment for X is Y."
    if low[1] in ("is", "are", "was", "were") and low[2] in ("the", "a", "an") and not _ends_open(low):
        return made(" ".join(w[2:]) + " " + low[1], a, "")
    # "What does X inhibit?": "X inhibits Y."
    if low[1] == "does" and len(w) > 3 and re.fullmatch(r"[a-z]{3,}", low[-1]) and low[-1] + "s" in VERBS | {"secretes", "do"} and low[-1] != "do":
        return made(" ".join(w[2:-1]) + " " + low[-1] + "s", a, "")
    # "What enzyme converts X into Y?": the answer goes where "what enzyme" was.
    for i in range(1, min(len(w), 8)):
        if low[i] in ("does", "do", "did") or low[i] == "of" and i == 1:
            return None
        if low[i] in BE or (low[i] in VERBS and (i > 1 or low[i].endswith("s"))):
            if low[i] in BE and (i + 1 >= len(w) or not DOES.match(low[i + 1]) or _ends_open(low)):
                return None
            noun = low[i - 1] if i > 1 else ""
            lean = a
            if noun in KIND and noun.rstrip("s") not in a.lower() and noun in ("nerve", "artery", "vein", "muscle", "ligament", "lobe", "nucleus", "valve"):
                lean = "the " + (a.lower() if a.istitle() and " " not in a else a) + " " + noun
            return made("", lean, " ".join(w[i:]))
    return None


def _ends_open(low):
    """"... associated with?": something is missing at the end, where the answer would go."""
    return low[-1] in ("with", "by", "to", "in", "on", "for", "from", "at", "of", "into", "through", "called", "as")

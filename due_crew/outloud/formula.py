"""A formula as a person says it: "\\frac{Odds}{1+Odds}" is "Odds over 1 plus Odds". Pure."""
import re

WORDS = {
    "times": "times", "cdot": "times", "ast": "times", "div": "over", "pm": "plus or minus", "leq": "at most", "le": "at most", "geq": "at least",
    "ge": "at least", "neq": "is not", "ne": "is not", "approx": "about", "sim": "about", "propto": "is proportional to", "infty": "infinity",
    "rightarrow": "leads to", "to": "leads to", "longrightarrow": "leads to", "Rightarrow": "leads to", "implies": "leads to",
    "uparrow": "↑", "downarrow": "↓", "sum": "the sum of", "circ": "degrees", "lt": "less than", "gt": "greater than", "ln": "natural log",
    "varepsilon": "epsilon", "varphi": "phi",
}
SAID = set("""log exp alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi chi psi omega sin cos tan
min max""".split())
_MATH = re.compile(r"\\\((.*?)\\\)|\\\[(.*?)\\\]|\[\$+\](.*?)\[/\$+\]|\[latex\](.*?)\[/latex\]|\$\$(.*?)\$\$", re.S)
# Typed without LaTeX: "TP/(TP+FN)", "(140 - age)/creatinine". There has to be some arithmetic in the brackets.
_SUM = r"\([^()]*[+×*−–-][^()]*\)"
_TYPED = re.compile(rf"{_SUM}\s*/\s*(?:{_SUM}|[\w.%]+)|[\w.%]+\s*/\s*{_SUM}")


def in_words(text):
    """Every formula in a card's text, said in words; the rest untouched."""
    text = _MATH.sub(lambda m: " " + said(next(g for g in m.groups() if g is not None)) + " ", text)
    if re.search(r"\\[a-z]+", text):
        text = said(text)
    return _TYPED.sub(lambda m: said(m[0]), text)


def inside(text):
    """Does `text` end in the middle of a formula?"""
    return text.count("\\(") > text.count("\\)") or text.count("\\[") > text.count("\\]")


def _power(m):
    p = (m[1] if m[1] is not None else m[2]).strip()
    if re.fullmatch(r"\d?[+-]", p):
        return p                                  # an ion's charge
    if p in ("\\circ", "\\prime"):
        return " degrees " if p == "\\circ" else " prime "
    if re.search(r"(?<!\d)10\s*$", m.string[:m.start()]):
        return f" to the {p} "
    return {"2": " squared ", "3": " cubed "}.get(p) or f" to the {p} "


def _over(m):
    return f" {m[1].strip()} over {m[2].strip()} "


def said(t):
    t = re.sub(r"\\(?:text|mathrm|mathbf|mathit|textbf|textit|operatorname|rm|bf)\s*\{([^{}]*)\}", r" \1 ", t)
    t = re.sub(r"\\(?:left|right|big|Big|displaystyle|limits|quad|qquad)(?![a-zA-Z])|\\[,;:! ]|\\\\", " ", t).replace("\\%", "%")
    t = re.sub(r"\\[dtc]?frac", r"\\frac", t)
    # From the inside out, so what is in the braces is already words.
    for _ in range(12):
        was = t
        t = re.sub(r"\^\s*(?:\{([^{}]*)\}|(\\circ|\w))", _power, t)
        t = re.sub(r"_\s*(?:\{([^{}]*)\}|(\w))", lambda m: (m[1] or m[2] or "") if (m[1] or m[2] or "").isdigit() else " " + (m[1] or m[2] or "") + " ", t)
        t = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r" the square root of \1 ", t)
        t = re.sub(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", _over, t)
        t = re.sub(r"\\frac\s*(\w)\s*(\w)", _over, t)
        if t == was:
            break
    t = re.sub(r"\\([a-zA-Z]+)", lambda m: f" {WORDS.get(m[1]) or (m[1].lower() if m[1].lower() in SAID else '')} ", t)
    t = re.sub(r"[{}()\\]", " ", t)
    t = re.sub(r"\s*/\s*", " over ", t)
    t = re.sub(r"(?<=[\w%])\s*\+\s*(?=[\w↑↓])", " plus ", t)
    t = re.sub(r"(?<![a-z]{3})\s*[-−–]\s*(?=[\w↑↓])|(?<=\w)\s+[-−–]\s+(?=[\w↑↓])", " minus ", t)
    t = re.sub(r"\s*[*×]\s*|(?<=\w)\s+x\s+(?=\w)", " times ", t).replace("=", " equals ")
    t = re.sub(r"\s<\s", " less than ", t)
    t = re.sub(r"\s>\s", " greater than ", t)
    return re.sub(r"\s+", " ", t).strip()

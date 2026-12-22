"""Out loud's judging, reading and conversation. Standard library only: python3 poc/tests/test_out_loud.py"""
import os
import sys

os.environ["OUT_LOUD_PURE"] = "1"
POC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [POC, os.path.join(POC, "out_loud")]
import lexicon  # noqa: E402  (the helper's own, so it is read from its folder)
import sounds  # noqa: E402
from out_loud import back, flow, judge, speech  # noqa: E402


def play(gen, replies, **thoughts):
    """Runs a conversation: what it did, listens answered in turn. `thoughts`: what the Mac's model says."""
    replies, done, sent = list(replies), [], None
    while True:
        try:
            do = gen.send(sent)
        except StopIteration:
            return done
        sent = replies.pop(0) if do[0] in ("listen", "ask") else thoughts.get(do[0])
        done.append(do)


def card(answer, front="Name it.", **kw):
    s = speech.spoken({"Front": front, "Back": answer}, "{{Front}}", "{{FrontSide}}<hr>{{Back}}", 0, False)
    return lambda *replies: play(flow.card(s, **kw), replies)


def grade(done):
    return done[-1]


def test_verdicts():
    for said, answers, want in (
        ("Um, protamine.", ["Protamine"], "right"),
        ("the ulnar nerve", ["radial"], "wrong"),
        ("thyroid and liver", ["lungs, liver and thyroid"], "part"),
        ("thyroid, lungs and liver", ["lungs, liver and thyroid"], "right"),
        ("low", ["decreased"], "right"),
        ("high", ["decreased"], "wrong"),
        ("high, no, low", ["decreased"], "sounds"),
        ("high PTH and low calcium", ["increased PTH, decreased calcium"], "right"),
        ("low PTH and high calcium", ["increased PTH, decreased calcium"], "sounds"),
        ("hypokalemia", ["hyperkalemia"], "wrong"),
        ("not radial", ["radial"], "wrong"),
        ("pneumococcus", ["Streptococcus pneumoniae (pneumococcus)"], "right"),
        ("", ["radial"], "wrong"),
        ("heart attack", ["Myocardial infarction"], "right"),
        ("low potassium", ["hypokalemia"], "right"),
        ("high potassium", ["hypokalemia"], "wrong"),
        ("small pupils", ["mydriasis"], "wrong"),
        ("hypotension", ["Decreased blood pressure"], "right"),
        ("kidney failure", ["heart failure"], "wrong"),
        ("Cushing disease", ["Cushing syndrome"], "sounds"),
        ("iron deficiency", ["iron deficiency anemia"], "sounds"),
    ):
        assert judge.verdict(said, answers) == want, (said, answers, judge.verdict(said, answers), want)


def test_a_right_answer_is_good_and_a_helped_one_hard():
    assert grade(card("Protamine")("protamine")) == ("answer", 3)
    assert grade(card("Lungs, liver and thyroid")("liver", "lungs and thyroid")) == ("answer", 2)
    assert grade(card("Protamine")("vitamin K")) == ("answer", 1)


def test_close_is_asked_about():
    c = card("Protamine sulfate")
    assert grade(c("protamine", "yes")) == ("answer", 3)
    assert grade(c("protamine", "no")) == ("answer", 1)
    assert ("note", "protamine", True) in c("protamine", "yes")


def test_what_was_taught_counts():
    assert grade(card("Bradykinin", extra=["the cough one"])("the cough one")) == ("answer", 3)
    assert grade(card("Bradykinin", blocked=["bradykinin"])("bradykinin")) == ("answer", 1)


def test_the_last_grade_can_be_changed_or_undone():
    assert grade(card("Protamine")("make that hard")) == ("regrade", 2)
    assert grade(card("Protamine")("I had it")) == ("regrade", 3)
    assert grade(card("Protamine")("undo")) == ("undo",)


def test_long_answers_and_my_own_grading_wait_for_me():
    long = card("ACE also breaks down bradykinin, so blocking it lets bradykinin build up in the lungs.")
    assert grade(long("it builds up", "good")) == ("answer", 3)
    assert grade(card("Protamine", you_grade=True)("protamine", "easy")) == ("answer", 4)


def test_the_macs_model_only_suggests():
    s = speech.spoken({"Front": "Name it.", "Back": "Protamine"}, "{{Front}}", "{{Back}}", 0, False)
    for reply, want in (("yes", 3), ("no", 1)):
        assert grade(play(flow.card(s), ["the heparin antidote", reply], same="yes")) == ("answer", want)
    assert grade(play(flow.card(s), ["vitamin K"], same="no")) == ("answer", 1)
    s = speech.spoken({"Front": "Why the cough?", "Back": "ACE also breaks down bradykinin, so blocking it lets it build up."}, "{{Front}}", "{{Back}}", 0, False)
    done = play(flow.card(s), ["bradykinin builds up", "yes"], how_much=["part", "ACE breaks it down"])
    assert grade(done) == ("answer", 2) and any("You left out: ACE breaks it down" in d[1] for d in done if d[0] == "say"), done
    assert grade(play(flow.card(s), ["bradykinin builds up", "good"], how_much=["part", "x"])) == ("answer", 3)
    assert grade(play(flow.card(s), ["bradykinin builds up", "yes"])) == ("answer", 3)


def test_a_formula_is_said_and_judged_in_order():
    s = speech.spoken({"Text": r"Risk, where \(P = {{c1::\frac{Odds}{1+Odds} }}\)"}, "{{cloze:Text}}", "{{cloze:Text}}", 0, True)
    assert s.read == "Risk, where P equals blank" and s.answers == ["Odds over 1 plus Odds"] and s.judged, s
    for said, want in (("odds over 1 plus odds", "right"), ("Odds / (1 + Odds)", "right"), ("odds divided by odds plus one", "right"),
                       ("one plus odds over odds", "wrong"), ("odds over one minus odds", "wrong"), ("odds over one", "wrong")):
        assert judge.verdict(said, s.answers) == want, said
    for typed, want in (("TP/(TP+FN)", "TP over TP plus FN"), ("1 - specificity", "1 minus specificity"), ("10<sup>3</sup>", "10 to the 3"),
                        ("heparin/warfarin", "heparin/warfarin"), ("Na<sup>+</sup>/K<sup>+</sup> ATPase", "Na+/K+ ATPase")):
        assert speech.plain(typed) == want, speech.plain(typed)
    assert judge.verdict("true positives over true positives plus false negatives", ["TP over TP plus FN"]) == "right"
    assert judge.verdict("over 65", [">65"]) == "right" and judge.verdict("under 65", [">65"]) == "wrong"
    assert judge.verdict("3 to 14 days", ["3 - 14 days"]) == "right"


def test_dashes_ratios_and_signs():
    for t, want in (("from 3 - 14 days post-MI", "from 3 to 14 days post-MI"), ("5-10%", "5 to 10%"), ("L4-L5", "L4 to L5"), ("a T-score of -2.5", "a T-score of minus 2.5"),
                    ("3:1", "3 to 1"), ("140/90", "140 over 90"), ("COVID-19, IL-2", "COVID-19, IL-2"), ("CD4+ T cells", "CD4+ T cells"),
                    ("Type IV hypersensitivity", "Type four hypersensitivity")):
        assert sounds.in_full(t) == want, sounds.in_full(t)


def test_shorthand_is_worked_out_from_the_card():
    def said(text, extra="", tags=""):
        s = speech.spoken({"Text": text, "Extra": extra}, "{{cloze:Text}}", "{{cloze:Text}}", 0, True, tags)
        return sounds.in_full(s.read, s.names)
    assert said("CN III palsy: {{c1::down and out}}") == "cranial nerve three palsy: blank"
    assert said("CN toxicity: give {{c1::hydroxocobalamin}}") == "cyanide toxicity: give blank"
    assert said("CO is {{c1::low}} in heart failure") == "cardiac output is blank in heart failure"
    assert said("CO shifts the curve {{c1::left}}", "Seen in smoke inhalation") == "carbon monoxide shifts the curve blank"
    assert said("BM shows {{c1::blasts}}") == "bone marrow shows blank"
    assert said("Anti-BM antibodies: {{c1::x}}", tags="Renal::Glomerular::Goodpasture") .startswith("Anti-BM")
    assert said("RR is {{c1::high}}", tags="Biostats::Cohort_studies") == "relative risk is blank"
    assert said("MI, DKA and COPD: {{c1::x}}") == "MI, DKA and COPD: blank"
    assert speech.plain("the median n. and radial a.") == "the median nerve and radial artery"
    assert judge.verdict("cranial nerve seven", ["CN VII"]) == "right"


def test_emphasis_follows_the_sentence():
    def said(t):
        return sounds.phonemes(t, lambda x: "<" + x + ">").rstrip(".?").split()
    for t, i, want in (("An increase in preload.", 1, "ˈɪnkɹˌis"), ("Diuretics increase urine output.", 1, "ɪnkɹˈis"), ("It decreases the rate.", 1, "dəkɹˈisᵻz"),
                       ("Patients present with fever.", 1, "pɹizˈɛnt"), ("Lead poisoning.", 0, "lˈɛd"), ("This can lead to edema.", 2, "lˈid"),
                       ("A meniscal tear.", 2, "tˈɛɹ"), ("Tears drain into the duct.", 0, "tˈɪɹz"), ("Separate the two.", 0, "sˈɛpəɹˌAt"),
                       ("Two separate genes.", 1, "sˈɛpəɹət"), ("Seen in the lung.", 1, "ɪn"), ("The arm.", 0, "ði"), ("The leg.", 0, "ðə")):
        assert said(t)[i] == want, (t, said(t))


def test_a_word_can_be_taught():
    guess = lambda x: {"zel": "zˈɛl"}.get(x, "<" + x + ">")      # noqa: E731
    assert sounds.respelled("YUR-ee-ace", guess) == "jˈɜɹiAs"
    lexicon.mine["urease"] = "jˈɜɹiAs"
    assert sounds.phonemes("Urease", guess) == "jˈɜɹiAs"
    lexicon.mine.clear()


def test_quiet_never_grades():
    done = card("Protamine")(None, None, None, "go", "protamine")
    assert grade(done) == ("answer", 3)
    assert [d for d in done if d[0] == "answer"] == [("answer", 3)]


def test_the_question_gives_its_own_words_away():
    assert judge.verdict("radial", ["Radial nerve"], asked="Which nerve is injured?") == "right"
    assert judge.verdict("radial", ["Radial nerve"]) != "wrong"
    assert judge.verdict("radial artery", ["Radial nerve"]) != "right"


def test_an_answer_is_read_back_as_a_sentence():
    ask = "What enzyme converts urea into ammonia?"
    for s in (speech.spoken({"Text": ask + "<br><br>{{c1::Urease}}"}, "{{cloze:Text}}", "{{cloze:Text}}", 0, True),
              speech.spoken({"Front": ask, "Back": "Urease"}, "{{Front}}", "{{Back}}", 0, False)):
        assert s.read == ask and s.said_back == "Urease converts urea into ammonia." and s.lean == ["Urease"], s
        assert ("say", s.said_back, ["Urease"]) in play(flow.card(s), ["pepsin"])
    for q, a, want in (
        ("Which nerve is injured in a midshaft humerus fracture?", "Radial", "The Radial nerve is injured in a midshaft humerus fracture."),
        ("What is the treatment for heparin overdose?", "Protamine", "The treatment for heparin overdose is Protamine."),
        ("What does warfarin inhibit?", "Epoxide reductase", "Warfarin inhibits Epoxide reductase."),
        # Not safe to turn around, so left alone.
        ("What enzyme is lead toxic to?", "ALA dehydratase", None),
        ("What gene is this disease associated with?", "HLA-B27", None),
        ("Why do ACE inhibitors cause a cough?", "Bradykinin", None),
    ):
        assert (back.back(q, a) or (None,))[0] == want, (q, back.back(q, a))


def test_abbreviations_and_units_are_said_as_on_a_ward():
    said = lambda t: sounds.phonemes(t, lambda x: "<" + x + ">")      # noqa: E731
    assert said("SIADH") == "ˌɛsˌIˌAdˌiˈAʧ" and said("ACE") == "ˈAs" and said("SSRIs").endswith("z")
    assert sounds.in_full("Na+ 135 mEq/L") == "sodium 135 milliequivalents per liter"
    assert sounds.in_full("factor V, stage III, IV fluids") == "factor five, stage three, IV fluids"
    assert said("NOT") == "nˈɑt"


def test_drug_names_go_by_their_endings():
    for w, ends in (("zelotinib", "ˈOtɪnˌɪb"), ("brexagliptin", "ɡlˈɪptɪn"), ("perigastritis", "ˈITɪs"), ("pembrolizumab", "ˈɪzəmˌæb")):
        got = lexicon.say(w, lambda x: x.replace("o", "O"))
        assert got.endswith(ends) and got.count("ˈ") == 1, (w, got)


def test_the_gap_is_read_as_blank_and_the_words_are_the_cards():
    s = speech.spoken({"Text": "Heparin is reversed by {{c1::protamine::drug}}, warfarin by {{c2::vitamin K}}."},
                      "{{cloze:Text}}", "{{cloze:Text}}", 0, True)
    assert s.answers == ["protamine"] and "protamine" not in s.read and "vitamin K" in s.read, s.read
    assert "protamine" in s.full


def test_why_reads_the_cards_own_extra():
    def note(extra):
        return speech.spoken({"Text": "ACE inhibitors cause a {{c1::cough}}.", "Extra": extra, "Lecture": "Heart failure and the kidney"},
                             "{{cloze:Text}}", "{{cloze:Text}}<br>{{Lecture}}{{#Extra}}{{Extra}}{{/Extra}}", 0, True)
    s = note("ACE also breaks down <b>bradykinin</b>.<img src='a.png'>")
    assert s.why == "ACE also breaks down bradykinin.", s.why
    assert note("").why == "Heart failure and the kidney"
    long = note("One two three four five six seven eight nine ten. " * 20).why
    assert long.endswith("ten.") and len(long.split()) <= speech.WHY_WORDS
    # Once Pip has moved on, it's the last card's; with the answer showing, this one's.
    done = play(flow.card(note(""), before=s), ["Wait, why?", "cough"])
    assert ("say", s.why, [], s) in done and [d[0] for d in done].count("ask") == 2 and grade(done) == ("answer", 3)
    assert ("say", s.why, [], s) in play(flow.shown(s), ["why?", "good"])
    assert ("say", "Answer this one first.") in play(flow.card(s), ["why", "cough"])


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} tests passed")

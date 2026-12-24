"""Out loud: its judging, reading, conversation, download and way in. Standard library only: python3 tests/test_outloud.py"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "due_crew", "outloud")]
import fakes  # noqa: E402

fakes.install_fake_requests(fakes.FakeWorker())
fakes.install_fake_aqt()
import lexicon  # noqa: E402  (the helper's own, so it is read from its folder)
import sounds  # noqa: E402
from due_crew.outloud import back, flow, judge, mixups, speech, stumble  # noqa: E402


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
        ("high, no, low", ["decreased"], "right"),       # they put themselves right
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
        ("Which nerve is injured in a midshaft humerus fracture?", "Radial", "The radial nerve is injured in a midshaft humerus fracture."),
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


def heard(text, after=0.0, off=""):
    h = flow.Heard(text)
    h.after, h.off = after, off
    return h


def test_a_slow_answer_is_offered_as_hard():
    ask = ("say", "Right. That took a while. Hard?")
    c = card("Protamine", "What reverses heparin?")
    assert grade(c(heard("protamine", 2))) == ("answer", 3) and ask not in c(heard("protamine", 2))
    assert ask in c(heard("protamine", 9), "yes") and grade(c(heard("protamine", 9), "yes")) == ("answer", 2)
    assert grade(c(heard("protamine", 9), None)) == ("answer", 2)
    done = c(heard("protamine", 9), "No, good.")
    assert grade(done) == ("answer", 3) and ("slower",) in done
    assert ask in c(heard("Is it protamine?", 5), "yes") and ask not in c(heard("Is it protamine?", 1))
    assert ask in c(None, heard("protamine", 1), "yes")          # after "take your time"
    assert ask not in card("Protamine", "What reverses heparin?", pace=14)(heard("protamine", 10))
    assert ask not in c(heard("say that again", 9), heard("protamine", 2))       # hearing it again starts the clock again


def test_a_stumble_is_put_right_and_costs_nothing():
    c = card("Metoprolol", "Which beta blocker is cardioselective?")
    done = c(heard("metoprolol", 1, "muh-TOH-pruh-lawl"), heard("metoprolol"))
    assert ("say", "Right. It's said Metoprolol. Your turn.", ["Metoprolol"]) in done and ("say", "There it is.", ["Metoprolol"]) in done
    assert ("status", "muh-TOH-pruh-lawl") in done and grade(done) == ("answer", 3)
    assert grade(c(heard("metoprolol", 1, "x"), None)) == ("answer", 3)
    p = sounds.phonemes("metoprolol", lambda x: x)
    assert sounds.shown(p) == "muh-TOH-pruh-lawl" and sounds.shown(sounds.phonemes("bradykinin", lambda x: x)) == "bray-duh-KY-nuhn"
    ways = stumble.wrong_ways(p)
    assert len(ways) == 2 and all(w.count("ˈ") == 1 for w in ways) and p not in ways, ways       # its last part is said nearly as loud anyway


def test_mixups_are_remembered_as_pairs():
    k = mixups.add([], 1, "a:0", "ulnar", "um, the radial nerve?")
    assert k == [dict(day=1, key="a:0", card="ulnar", said="radial")]
    assert mixups.add(k, 1, "a:0", "ulnar", "radial") is k                      # once a day for a card
    k = mixups.add(k, 2, "b:0", "radial nerve", "ulnar")
    assert mixups.count(k, "ulnar", "radial") == 2 == mixups.count(k, "radial", "the ulnar nerve")
    assert mixups.usual(k, "ulnar") is None                                      # "radial" may only be how something was misheard
    k = mixups.real(k, "ulnar", "radial")
    assert mixups.usual(k, "ulnar") == "radial" and mixups.usual(k, "radial") == "ulnar" and mixups.usual(k, "median") is None
    assert mixups.usual(mixups.real(k, "ulnar", "radial", "Radial"), "ulnar") == "Radial"
    assert mixups.drop(k, "a:0") == k[1:]
    for said, answer in (("low", "increased"), ("yes", "no"), ("I really have no idea about that one", "ulnar"), ("heart attack", "myocardial infarction")):
        assert mixups.add([], 1, "a:0", answer, said) == [], (said, answer)


def test_the_search_finds_an_answer_and_not_a_mention():
    rx = lambda name, text: bool(re.search(mixups.search(name), text))      # noqa: E731
    assert rx("radial", "Wrist drop is the {{c1::<b>radial nerve</b>::nerve}}.\x1f")
    assert rx("radial", "Which nerve is damaged in wrist drop?\x1f<div>Radial.</div>")
    assert rx("vitamin k", "x {{c2::vitamin K}} y")
    assert not rx("radial", "The pulse of the radial artery\x1fwrist") and not rx("radial", "{{c1::radial artery thrombosis}}")


def test_two_mixed_up_are_asked_side_by_side():
    a = speech.spoken({"Front": "Which nerve is damaged in wrist drop?", "Back": "Radial"}, "{{Front}}", "{{FrontSide}}<hr>{{Back}}", 0, False)
    c = card("Ulnar", "Which nerve is damaged in claw hand?")
    mixed = {"times": 2, "name": "radial", "other": a}
    s = speech.spoken({"Front": "Which nerve is damaged in claw hand?", "Back": "Ulnar"}, "{{Front}}", "{{FrontSide}}<hr>{{Back}}", 0, False)
    done = play(flow.card(s), ["radial", "yes", "radial", "ulnar"], mixed=mixed)
    says = [d[1] for d in done if d[0] == "say"]
    assert "You've mixed that up with radial twice now. Want the two side by side?" in says[0] and says[-1] == "That's them untangled.", says
    assert [[x[1] for x in d[1]] for d in done if d[0] == "pair"] == [[False, False], [True, False], [True, False], [True, True], []]
    assert grade(done) == ("answer", 1)
    assert not any(d[0] == "pair" for d in play(flow.card(s), ["radial", "no"], mixed=mixed))
    done = play(flow.card(s), ["radial", "yes", None, "radial"], mixed=mixed)
    assert [d[1] for d in done if d[0] == "say"][-1] == "We'll come back to those." and grade(done) == ("answer", 1)
    assert play(flow.card(s), ["radial", "yes", "stop"], mixed=mixed)[-1] == ("stop",)
    assert grade(c("radial")) == ("answer", 1)


def test_pip_gets_one_wrong():
    s = speech.spoken({"Text": "Heparin is reversed by {{c1::protamine::drug}}."}, "{{cloze:Text}}", "{{cloze:Text}}", 0, True)
    go = lambda *r: play(flow.card(s, guess="vitamin K"), r)      # noqa: E731
    done = go("No, that's warfarin. Heparin is protamine.")
    assert done[1][1] == "My turn. Heparin is reversed by vitamin K?" and grade(done) == ("answer", 3), done
    assert grade(go("protamine")) == ("answer", 3)
    assert ("say", "What is it, then?") in go("No.", "protamine") and grade(go("No.", "protamine")) == ("answer", 3)
    done = go("Yes.")
    assert ("say", "It fooled me too.") in done and grade(done) == ("answer", 1)
    assert grade(go("no, it's warfarin")) == ("answer", 1) and grade(go("skip")) == ("answer", 1)
    b = speech.spoken({"Front": "What enzyme converts urea into ammonia?", "Back": "Urease"}, "{{Front}}", "{{Back}}", 0, False)
    assert play(flow.card(b, guess="arginase"), ["urease"])[1][1] == "My turn. Arginase converts urea into ammonia?"


# ---- the download

def place(tmp, there, cut=None, bad=()):
    """voice_setup on files of a few bytes, from a pretend internet: `there` is {address: bytes}. `cut`: (address, after how
    many bytes) the connection goes, once. `bad`: addresses that come down damaged once. Gives (module, what was asked)."""
    import hashlib
    from due_crew.outloud import voice_setup as V
    asked, cut, bad = [], list(cut or ()), list(bad)

    class Answer:
        def __init__(self, url, have):
            self.url, self.body, self.status_code = url, there.get(url), 206 if have else 200
            if self.body is None:
                self.status_code = 404
            else:
                self.body = self.body[have:]

        __enter__ = lambda self: self
        __exit__ = lambda self, *a: False

        def raise_for_status(self):
            if self.status_code == 404:
                e = OSError("404")
                e.response = self
                raise e

        def iter_content(self, _n):
            body = self.body
            if self.url in bad:
                bad.remove(self.url)
                body = b"x" * len(body)
            for i in range(0, len(body), 10):
                if cut and cut[0] == self.url and i >= cut[1]:
                    cut.clear()
                    raise OSError(None, "The connection was lost")
                yield body[i:i + 10]

    def get(url, stream, timeout, headers):
        have = int(headers["Range"][6:-1]) if headers else 0
        asked.append((url, have))
        return Answer(url, have)

    def row(name, body, *urls):
        return (name, len(body), hashlib.sha256(body).hexdigest(), urls)
    sys.modules["requests"].get = get
    os.environ["OUT_LOUD_HOME"] = tmp
    V.VOICE_FILES = (row("voice", b"v" * 100, "a/{}", "b/{}"),)
    V.EARS_FILES = ((row("ears/model.bin", b"e" * 60, "ours/ears-{}"), row("ears/small.json", b"s" * 5, "ours/ears-{}")),
                    (row("ears/model.bin", b"w" * 120, "whole/{}"), row("ears/whole.json", b"j" * 5, "whole/{}")))
    V.Install._libraries = lambda self: None
    V.Install._rest = lambda self, seconds: None
    return V, asked


ALL = {"a/voice": b"v" * 100, "ours/ears-model.bin": b"e" * 60, "ours/ears-small.json": b"s" * 5,
       "whole/model.bin": b"w" * 120, "whole/whole.json": b"j" * 5}


def in_a_folder(test):
    import tempfile
    from due_crew.outloud import voice_setup as V
    was = V.VOICE_FILES, V.EARS_FILES, V.Install._libraries, V.Install._rest
    with tempfile.TemporaryDirectory() as tmp:
        try:
            test(tmp)
        finally:
            V.VOICE_FILES, V.EARS_FILES, V.Install._libraries, V.Install._rest = was
            os.environ.pop("OUT_LOUD_HOME", None)


def files(tmp):
    return sorted(os.path.relpath(os.path.join(at, n), tmp).replace(os.sep, "/") for at, _d, names in os.walk(tmp) for n in names)


def test_download_all_and_checked():
    def go(tmp):
        V, asked = place(tmp, ALL)
        V.Install(lambda *a: None).run()
        assert files(tmp) == ["models/ears/model.bin", "models/ears/small.json", "models/voice", V.MARK]
        asked.clear()
        V.Install(lambda *a: None).run()
        assert asked == []                                   # what's here and right isn't fetched again
    in_a_folder(go)


def test_download_carries_on():
    def go(tmp):
        V, asked = place(tmp, ALL, cut=("a/voice", 40))
        V.Install(lambda *a: None).run()
        assert asked[:2] == [("a/voice", 0), ("a/voice", 40)]          # the line went at 40: from there, not from the start
        with open(os.path.join(tmp, "models", "voice"), "rb") as f:
            assert f.read() == ALL["a/voice"]
    in_a_folder(go)


def test_download_stops_and_keeps():
    def go(tmp):
        V, asked = place(tmp, ALL)
        job = V.Install(lambda done, mb, last: None)
        full = sys.modules["requests"].get

        def get(url, **kw):
            answer = full(url, **kw)
            blocks = answer.iter_content
            def some(n):
                for i, b in enumerate(blocks(n)):
                    if i == 3:
                        job.stop()
                    yield b
            answer.iter_content = some
            return answer
        sys.modules["requests"].get = get
        try:
            job.run()
        except V.Stopped:
            pass
        else:
            raise AssertionError("it went on")
        assert files(tmp) == ["models/voice.part"] and not V.ready()
        sys.modules["requests"].get = full
        asked.clear()
        V.Install(lambda *a: None).run()
        assert asked[0] == ("a/voice", 40)
    in_a_folder(go)


def test_download_damaged_and_elsewhere():
    def go(tmp):
        V, asked = place(tmp, ALL, bad=["a/voice"])
        V.Install(lambda *a: None).run()
        assert [u for u, _h in asked][:2] == ["a/voice", "a/voice"]    # damaged: dropped, and fetched whole
    in_a_folder(go)

    def other(tmp):
        there = {k: v for k, v in ALL.items() if k != "a/voice"}
        V, asked = place(tmp, {**there, "b/voice": ALL["a/voice"]})
        V.Install(lambda *a: None).run()
        assert [u for u, _h in asked][:2] == ["a/voice", "b/voice"]
    in_a_folder(other)


def test_download_whole_ears_when_ours_are_gone():
    def go(tmp):
        V, asked = place(tmp, {k: v for k, v in ALL.items() if not k.startswith("ours")})
        V.Install(lambda *a: None).run()
        assert files(tmp) == ["models/ears/model.bin", "models/ears/whole.json", "models/voice", V.MARK]
        assert [u for u, _h in asked].count("a/voice") == 1            # the voice isn't fetched twice for it
    in_a_folder(go)

    def none(tmp):
        V, _asked = place(tmp, {"a/voice": ALL["a/voice"]})
        try:
            V.Install(lambda *a: None).run()
        except RuntimeError as e:
            assert "send feedback" in str(e) and not os.path.exists(os.path.join(tmp, V.MARK))
        else:
            raise AssertionError("ready with no ears")
    in_a_folder(none)


# ---- the way in: the board's line and window, pressed as the board does

def test_way_in():
    import tempfile
    import due_crew as dc
    from aqt import mw
    from aqt.deckbrowser import DeckBrowser
    from due_crew import app, board, uses
    from due_crew.outloud import offer
    from due_crew.outloud import voice_setup as V
    conf, page, jobs, started = {}, [], [], []
    mw.addonManager.getConfig, mw.addonManager.writeConfig = lambda n: dict(conf), lambda n, c: conf.update(c)
    mw.col = object()
    kept = app.cfg, app.save_cfg, app.board_eval, app.board_up, offer._swap, V.Install, offer.threading.Thread, V.ready
    app.cfg, app.save_cfg = lambda: dict(conf), lambda c: (conf.clear(), conf.update(c))
    app.board_eval, app.board_up, offer._swap = page.append, lambda: True, lambda: page.append("swap")

    class Job:
        mb = 558

        def __init__(self, tell):
            self.tell, self.halted = tell, False
            jobs.append(self)

        def run(self):
            pass

        def stop(self):
            self.halted = True
    V.Install = Job
    offer.threading.Thread = lambda target, daemon: type("T", (), {"start": lambda self: None})()
    here = [False]
    V.ready = lambda: here[0]
    press = lambda what: dc._on_js(False, "duecrew:outloud:" + what + "|" + board.BOARD_KEY, DeckBrowser())      # noqa: E731
    try:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ["OUT_LOUD_HOME"] = tmp
            line = board.outloud_line(offer.row_view())
            assert "Hear one" in line and "duecrew:outloud:" in line and offer.row_view()["mb"] < 600
            assert dc._on_js(False, "duecrew:outloud:get", DeckBrowser()) and not jobs      # without the board's key: nothing
            press("see")
            assert "Pip reads you the card" in page[-1] and not jobs and board.outloud_line(offer.row_view()) == ""       # met; nothing fetched
            page.clear()
            offer.toggle()                                              # the key, before it's here: the window, no more
            assert page and not jobs and not offer.on()
            press("get")
            press("get")
            assert len(jobs) == 1 and offer.state() == "working"
            jobs[0].tell(120, 558, False)
            assert offer.row_view()["done"] == 120 and "120" in page[-1]
            press("stop")
            assert jobs[0].halted
            offer._over(jobs[0], None)
            assert offer.state() == "offer"
            press("get")
            offer._over(jobs[1], "The connection was lost at 120 MB.")
            assert offer.state() == "failed" and "The connection was lost" in page[-1]
            press("get")
            offer._over(jobs[0], "")                                    # an older job's end is nobody's
            assert offer.state() == "working"
            here[0] = True
            offer._over(jobs[2], "")
            assert offer.state() == "ready"
            assert uses.part_of("outloud", "get") == "outloud" and uses.part_of("outloud", "later") is None
            assert not started
    finally:
        os.environ.pop("OUT_LOUD_HOME", None)
        app.cfg, app.save_cfg, app.board_eval, app.board_up, offer._swap, V.Install, offer.threading.Thread, V.ready = kept
        offer._now.update(session=None, install=None, error="", done=0, mb=0, began=None)


def test_twins_and_words_said_the_same():
    assert "hypokalemia" in judge.twins("hyperkalemia") and "Afferent arteriole" not in judge.twins("Afferent arteriole")
    assert judge.twins("radial") == [] and "ureter" in judge.twins("urethra")
    assert judge.other_one("nephrotic syndrome", ["nephritic syndrome"]) and not judge.other_one("nephritic, not nephrotic", ["nephritic"])
    for a, b in (("ileum", "ilium"), ("common peroneal nerve", "common perineal")):
        assert judge.verdict(b, [a], asked="Which nerve?") == "right"             # nobody can hear which
    for a, b in (("hypokalemia", "hyperkalemia"), ("glucagon", "glycogen"), ("ureter", "urethra"), ("dysphagia", "dysphasia")):
        assert judge.verdict(b, [a]) != "right" and judge.verdict(a, [b]) != "right"


def test_two_buttons_never_hard():
    s = speech.spoken({"Front": "What reverses heparin?", "Back": "Protamine"}, "{{Front}}", "{{Back}}", 0, False)
    for waited in (0, 60):
        done = play(flow.card(s, two=True), [heard("protamine", waited)])
        assert ("answer", 3) in done and not any("Hard" in str(d) for d in done)


def test_kept_from_the_test_addon():
    from due_crew import app
    from due_crew.outloud import kept
    import json
    import tempfile
    was = app._profile_files, kept.__file__
    with tempfile.TemporaryDirectory() as tmp:
        try:
            theirs = os.path.join(tmp, "addons21", "due_crew_out_loud", "user_files")
            os.makedirs(theirs)
            os.makedirs(os.path.join(tmp, "p"))
            with open(os.path.join(theirs, "said.json"), "w") as f:
                json.dump({"urease": "YUR-ee-ace"}, f)
            kept.__file__ = os.path.join(tmp, "addons21", "due_crew", "outloud", "kept.py")
            app._profile_files = lambda: os.path.join(tmp, "p")
            kept._STORE.update(path=None, data=None, disk=None)
            assert kept.get("words") == {"urease": "YUR-ee-ace"} and kept.get("mixed") == []
            kept.put("words", {})
            kept._STORE.update(path=None, data=None, disk=None)
            assert kept.get("words") == {}                    # once: what's forgotten here doesn't come back
        finally:
            app._profile_files, kept.__file__ = was
            kept._STORE.update(path=None, data=None, disk=None)


def test_just_see_is_quick():
    """Pip reads nothing, a right answer goes by without a word, and a miss gets the answer alone."""
    heard = lambda text, after=0: _after(flow.Heard(text), after)      # noqa: E731
    says = lambda done: [d[1] for d in done if d[0] == "say"]          # noqa: E731
    s = speech.spoken({"Text": "A midshaft fracture can injure the {{c1::radial}} nerve."}, "{{cloze:Text}}", "{{cloze:Text}}", 0, True)
    last = speech.spoken({"Front": "What reverses heparin?", "Back": "Protamine"}, "{{Front}}", "{{Back}}", 0, False)
    go = lambda *r, **kw: play(flow.card(s, quick=True, **{"before": last, **kw}), r)      # noqa: E731
    done = go(heard("radial", 30))                                     # however long they looked at it
    assert not says(done) and grade(done) == ("answer", 3) and done[1][0] == "listen" and done[1][3] > 12, done
    for miss in (go("ulnar"), go("skip")):
        assert says(miss) == ["radial."] and grade(miss) == ("answer", 1)
    assert go("radial").index(("flip",)) > 1                           # hidden till they've said something
    assert says(go("say that again", "radial")) == [] and any(d[0] == "ask" and d[1] == s.read for d in go("say that again", "radial"))
    # read aloud, or the last answer said over, isn't an answer to this one
    for first in ("a midshaft fracture can injure the", heard("protamine", 1)):
        assert grade(go(first, "radial")) == ("answer", 3), first
    assert grade(go(heard("protamine", 9))) == ("answer", 1) and grade(go("ulnar", before=None)) == ("answer", 1)
    assert says(go("radial", "good", you_grade=True)) == [] and grade(go("radial", "easy", you_grade=True)) == ("answer", 4)
    long = speech.spoken({"Front": "Why the cough?", "Back": "ACE also breaks down bradykinin, so blocking it lets it build up."}, "{{Front}}", "{{Back}}", 0, False)
    assert says(play(flow.card(long, quick=True), ["it builds up", "yes"])) == ["Did you have it?"]
    parts = speech.spoken({"Front": "Check what?", "Back": "Lungs, liver and thyroid"}, "{{Front}}", "{{Back}}", 0, False)
    done = play(flow.card(parts, quick=True), ["liver", "lungs and thyroid"])
    assert says(done) == ["Not all of it. What else?"] and grade(done) == ("answer", 2)


def test_what_is_typed_is_read_as_a_person_would():
    read = lambda t: sounds.in_full(speech.plain(t))      # noqa: E731
    for t, want in (
        ("Warfarin is a(n) anticoagulant", "Warfarin is an anticoagulant"), ("A(n) MRI, a(n) unit", "An MRI, a unit"), ("a(n) ___ hormone", "a blank hormone"),
        ("Name the drug(s) used", "Name the drugs used"), ("What enzyme(s) convert(s) A --> B?", "What enzymes convert A to B?"),
        ("Which side effect(s) is/are seen?", "Which side effects are seen?"), ("Physiologic(al) jaundice", "Physiological jaundice"),
        ("nerve and/or artery", "nerve and or artery"), ("his/her diagnosis", "his or her diagnosis"), ("Pt c/o SOB s/p MI 2/2 CAD", "Patient complaining of SOB status post MI secondary to CAD"),
        ("PT and pts", "PT and patients"), ("fever x 3 days", "fever for 3 days"), ("5 mg q6h", "5 milligrams every 6 hours"), ("Decr. preload, incr. HR", "Decreased preload, increased HR"),
        ("Na+/K+ ATPase", "sodium potassium ATPase"), ("L4/L5, T3/T4", "L4 L5, T3 T4"), ("heparin/warfarin", "heparin or warfarin"), ("5' → 3'", "5 prime to 3 prime"),
        ("1° vs 2° disease", "primary versus secondary disease"), ("2° burn, 37°C", "2 degrees burn, 37 degrees Celsius"), ("HbA1c >/= 6.5%", "HbA1c at least 6.5%"),
        ("#1 cause", "number 1 cause"), ("β-blockers", "beta-blockers"), ("The cause is [...].", "The cause is blank."), ("65 y.o. man", "65 year old man"),
    ):
        assert " ".join(read(t).split()) == want, (t, read(t))


def test_an_answer_makes_sense_or_doesnt():
    """Some 640 answers as people say them. None that's wrong is ever taken, and nearly all the rest go the way they would with a person."""
    letter, off, taken = {"right": "R", "sounds": "S", "part": "P", "wrong": "W"}, [], []
    with open(os.path.join(HERE, "out_loud_answers.txt"), encoding="utf-8") as f:
        rows = [line.rstrip("\n").split("|") for line in f if line[0] != "#"]
    for ask, answer, said, want in rows:
        got = letter[judge.verdict(said, [speech.plain(answer)], asked=speech.plain(ask))]
        if got not in want:
            (taken if got == "R" and "W" in want else off).append((ask, answer, said, got, want))
    assert not taken and len(rows) > 600 and len(off) <= 12, (taken, len(off), off)
    for said, answer, want in (("warfarin, no wait, heparin", "heparin", "right"), ("heparin, actually warfarin", "heparin", "sounds"), ("vitamin D", "vitamin A", "wrong"),
                               ("insulin resistance", "insulin", "sounds"), ("no", "Yes", "wrong"), ("yes it does", "Yes", "right"), ("nope", "False", "right")):
        assert judge.verdict(said, [answer]) == want, (said, answer, judge.verdict(said, [answer]))
    yes_no = card("Yes", front="Does it cross the placenta?")
    assert grade(yes_no("yes")) == ("answer", 3) and grade(yes_no("no")) == ("answer", 1)


def test_there_is_always_a_way_on_from_a_pause():
    done = card("Protamine")("pause", "go", "protamine")
    assert ("listen", [], flow.GO, 600) in done and grade(done) == ("answer", 3)
    with open(os.path.join(ROOT, "due_crew", "outloud", "window.py"), encoding="utf-8") as f:
        assert "self.pause.setVisible(up or self.paused)" in f.read()


def test_the_log():
    """Off, it isn't there. On, every line is whole, and what it holds comes out in one zip."""
    import json
    import tempfile
    import zipfile
    from due_crew.outloud import log
    with tempfile.TemporaryDirectory() as tmp:
        assert log.sessions(tmp) == []
        kept = log.Log(tmp, way="see")
        kept.add("asks", id=1, do="listen", nothing=None)
        kept.add("back", id=1, heard="β “radial”", bad=object())
        with open(kept.clip(1), "wb") as f:
            f.write(b"sound")
        with open(os.path.join(kept.folder, "log.jsonl"), encoding="utf-8") as f:
            lines = [json.loads(x) for x in f]
        assert [x["event"] for x in lines] == ["start", "asks", "back"] and lines[1]["do"] == "listen" and "nothing" not in lines[1]
        with zipfile.ZipFile(log.save(tmp, tmp)) as z:
            assert sorted(n.split("/")[1] for n in z.namelist()) == ["1.ogg", "log.jsonl"]
        log.forget(tmp)
        assert log.sessions(tmp) == []
        for i in range(log.KEEP + 3):
            os.makedirs(os.path.join(tmp, log.NAME, f"2026-01-{i:02d}"))
        log.Log(tmp)
        assert len(log.sessions(tmp)) == log.KEEP
    assert ("flag",) in card("Protamine")("flag that", "protamine") and grade(card("Protamine")("flag that", "protamine")) == ("answer", 3)


def _after(heard, seconds):
    heard.after = seconds
    return heard


def test_over_another_app_it_never_takes_over():
    """Qt's raise_() on a Mac brings the app to the front, so once Pip's window floats over another one it's shown, never raised."""
    folder = os.path.join(ROOT, "due_crew", "outloud")
    calls = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".py"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                calls[name] = f.read()
    assert not [n for n, text in calls.items() if "activateWindow" in text or n != "window.py" and ".raise_(" in text]
    text = calls["window.py"]
    floats = text[text.index("    def float("):text.index("    def mousePressEvent(")]
    assert text.count("self.raise_()") == 2 and "        if not out: " in floats and floats.index("if not out: ") < floats.index("self.raise_()")
    assert "WA_ShowWithoutActivating" in text and "F.WindowDoesNotAcceptFocus" in floats and "F.WindowStaysOnTopHint" in floats


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} tests passed")

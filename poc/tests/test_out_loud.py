"""Out loud's judging, reading and conversation. Standard library only: python3 poc/tests/test_out_loud.py"""
import os
import sys

os.environ["OUT_LOUD_PURE"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from out_loud import flow, judge, speech  # noqa: E402


def play(gen, replies):
    """Runs a conversation: what it did, listens answered in turn."""
    replies, done, sent = list(replies), [], None
    while True:
        try:
            do = gen.send(sent)
        except StopIteration:
            return done
        sent = replies.pop(0) if do[0] == "listen" else None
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


def test_quiet_never_grades():
    done = card("Protamine")(None, None, None, "go", "protamine")
    assert grade(done) == ("answer", 3)
    assert [d for d in done if d[0] == "answer"] == [("answer", 3)]


def test_the_gap_is_read_as_blank_and_the_words_are_the_cards():
    s = speech.spoken({"Text": "Heparin is reversed by {{c1::protamine::drug}}, warfarin by {{c2::vitamin K}}."},
                      "{{cloze:Text}}", "{{cloze:Text}}", 0, True)
    assert s.answers == ["protamine"] and "protamine" not in s.read and "vitamin K" in s.read, s.read
    assert "protamine" in s.full


if __name__ == "__main__":
    tests = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for t in tests:
        t()
    print(f"{len(tests)} tests passed")

# Out loud

Verbal reviews on Anki's own review screen (3.11.8, Beta): Pip reads the card, you answer, it's graded there and then.

Anyone can find it, and nothing downloads till the person has read what it is and how big, and pressed Download: a line on the
board (shown till it's opened or put away), Settings › Study › Reviewing, Tools › Due Crew › Out loud, Control-Option-A (Ctrl+Alt+A). All
open one window over the board (`board/outloud.py`) with a sample to hear. The download is about 560 MB (the voice in half
precision, the ears in 8 bits, a Python of its own) into a folder outside Anki; it shows how far it is, stops, carries on where it
stopped, and each file is checked. Settings' Remove takes all of it off. After that nothing said and nothing on a card leaves the
computer, and what is said is written to no file (but for the log, below, if you turn it on, and `out_loud.json` in the profile's folder: the wordings you had counted or
taken back, what was said for what, and the words you taught Pip).

The two files made for it (the ears in 8 bits) come from this repository's release `pip-voice-1`, which Actions › "Pip's voice
files" makes when it's run by hand; till that exists the same ears come whole from their makers, about 235 MB more.

- A short answer is judged: right is Good, right after a nudge is Hard, a miss is Again. Close enough to doubt, it asks.
- A long answer, or with "I'll grade" on, is read out and you say the grade.
- An answer said another way counts: another name for it (`said/same.txt`), the same ideas in any order or part of speech
  (`sense.py`, `said/alike.txt`: "inhibits the proton pump"), "low potassium" for hypokalemia, "half" for 50%, a formula in words, or, on a Mac with Apple Intelligence, what the Mac's own model says means the same (it can only offer; you say yes).
- Pip has a small window: your words as you say them, and every option behind its "…" (how you get the card, the voice, its speed,
  "I'll grade myself", Teach Pip a word, Stop). Drag it anywhere. It never repeats the card behind it; with another app in
  front it floats over that one, and there it shows the question and the grades. With headphones on, you can answer over Pip.
- "Why?" reads the card's own Extra: the last card's, or this one's once its answer shows.
- **Keep a log, to fix Pip** (in its options, off till you turn it on): each card, a recording of what you said, what Pip heard, how it
  judged that and the grade. Say "flag that" when something's wrong. It stays in your profile's folder; Save the log makes one file in
  Downloads for you to send, or not.
- Teach Pip a word fixes a name it says wrong, on this computer (`out_loud.json`).
- **Card: Both, Just hear, Just see.** Just see is the quick one: you read the card yourself and say the answer (it stays hidden till
  you do). Pip has it ready and listens from the start: right, and the next card is up; missed, and Pip says the answer alone.
  Reading a card aloud, or saying the last answer over, isn't
  taken for an answer; the time you spend reading isn't a slow answer, so "Hard?" isn't asked.
- Each word lights up on the card as Pip says it. Or Just hear: the lights go down till you answer (never on a card
  with a picture), and only your own words are on the screen; "show me" uncovers one.
- The second time one card's answer is said for another's, Pip offers the two side by side: practice, never graded
  (`out_loud.json`). Now and then Pip gives one of those wrong answers itself, for you to put right.
- A right answer after a long quiet (`pace`, 8 seconds; half with "um" or "is it") is offered as Hard. Say "no" and it
  stays Good, and Pip waits longer from then on. Say nothing and it's Hard.
- A name said with the weight on the wrong part is still right; Pip says it properly and you can say it back.
- "Hang on", "say that again", "skip", "make that hard", "I had it", "undo", "stop". Space and 1 to 4 work as always.

| File | What |
|---|---|
| `session.py` | the review screen: hooks, grades, undo |
| `flow.py`, `judge.py`, `speech.py` | one card's conversation, is it right, what is read (pure) |
| `engine.py`, `worker.py` | the helper process: Kokoro speaks, Whisper listens |
| `sounds.py`, `lexicon.py`, `emphasis.py`, `formula.py`, `short.py` | how a card is said: each word looked up, what to lean on, formulas, shorthand (pure) |
| `sense.py` | does it mean the same: both as sets of ideas (pure) |
| `log.py` | the log, when it's on |
| `back.py`, `same.py` | question and answer as one sentence; other names for one thing (pure) |
| `think.py`, `think.swift` | the Mac's own model, asked if a doubtful answer means the same |
| `offer.py` | the way in: the window's presses, the download, the key, start and stop |
| `kept.py` | what it keeps on this computer |
| `teach.py`, `pip_art.py` | Teach Pip a word; your own Pip, headphones on |
| `voice_setup.py` | the download: the models, checked, and the helper's own Python |
| `mixups.py` | what gets said for what, and when to bring it up (pure) |
| `stumble.py` | was a name said with the weight in the right place, from the sound itself (in the helper) |
| `window.py` | Pip's small window |
| `page.js` | on the card's page: the word being read, the lights down, two cards side by side |

`said/words.txt.gz` and `two.txt` are made by `tools/pronunciations.py` from misaki (hexgrad, Apache 2.0) and Wiktionary
(by way of wiki-pronunciation-dict, CC BY-SA 3.0), so `words.txt.gz` is CC BY-SA 3.0. The rest of `said/` is written by hand.
A word in none of them is guessed by eSpeak NG (GPL, in the helper's own Python, not in this package).

With Two buttons on, 2, 3 and 4 are Good here too, and "Hard?" is never asked.

Tests: `python3 tests/test_outloud.py`; `tools/outloud/try_it.py` runs it in real Anki with recordings (`record.py`) for a
microphone, and needs the downloaded folder, so CI doesn't run it.

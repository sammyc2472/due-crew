# Out loud

Verbal reviews on Anki's own review screen: Pip reads the card, you answer, it's graded there and then. A test add-on
beside Due Crew, meant to move into it.

Open a deck, then Tools › Out loud › Start (Control-Option-A on a Mac). The first start downloads the voice and the
recognizer (about 850 MB) into a folder outside Anki; Tools › Out loud › Remove Pip's voice deletes it. After that nothing
said and nothing on a card leaves the computer, and what is said is never written to a file, but for the wording you had
counted or taken back (`user_files/learned.json`).

- A short answer is judged: right is Good, right after a nudge is Hard, a miss is Again. Close enough to doubt, it asks.
- A long answer, or with "I'll grade" on, is read out and you say the grade.
- An answer said another way counts: another name for it (`said/same.txt`), "low potassium" for hypokalemia, a formula in
  words, or, on a Mac with Apple Intelligence, what the Mac's own model says means the same (it can only offer; you say yes).
- Pip has a small window: your words as you say them, and every option behind its "…" (hide the card, the voice, its speed,
  "I'll grade myself", Teach Pip a word, Stop). Drag it anywhere. It never repeats the card behind it; with another app in
  front it floats over that one, and there it shows the question and the grades. With headphones on, you can answer over Pip.
- "Why?" reads the card's own Extra: the last card's, or this one's once its answer shows.
- Teach Pip a word fixes a name it says wrong, on this computer (`user_files/said.json`).
- Each word lights up on the card as Pip says it. Or hide the cards: the lights go down till you answer (never on a card
  with a picture), and only your own words are on the screen; "show me" uncovers one.
- The second time one card's answer is said for another's, Pip offers the two side by side: practice, never graded
  (`user_files/mixups.json`). Now and then Pip gives one of those wrong answers itself, for you to put right.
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
| `back.py`, `same.py` | question and answer as one sentence; other names for one thing (pure) |
| `think.py`, `think.swift` | the Mac's own model, asked if a doubtful answer means the same |
| `teach.py`, `pip_art.py` | Teach Pip a word; your own Pip from Due Crew, when it's installed |
| `voice_setup.py` | the helper's own Python, once |
| `mixups.py` | what gets said for what, and when to bring it up (pure) |
| `stumble.py` | was a name said with the weight in the right place, from the sound itself (in the helper) |
| `window.py`, `menu.py`, `pip/` | Pip's small window, the menu, Pip |
| `page.js` | on the card's page: the word being read, the lights down, two cards side by side |

`said/words.txt.gz` and `two.txt` are made by `poc/tools/pronunciations.py` from misaki (hexgrad, Apache 2.0) and Wiktionary
(by way of wiki-pronunciation-dict, CC BY-SA 3.0), so `words.txt.gz` is CC BY-SA 3.0. The rest of `said/` is written by hand.
A word in none of them is guessed by eSpeak NG (GPL, in the helper's own Python, not in this package).

Tests: `python3 poc/tests/test_out_loud.py`; `poc/tests/out_loud_anki.py` runs it all in real Anki with recordings for a
microphone. CI runs neither.

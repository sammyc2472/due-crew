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
- Your words show in the strip as you say them. With headphones on, you can answer over Pip.
- "Why?" reads the card's own Extra: the last card's, or this one's once its answer shows.
- Tools › Out loud › Teach Pip a word fixes a name it says wrong, on this computer (`user_files/said.json`).
- Each word lights up on the card as Pip says it. Or Hide cards, in the strip: the card stays covered till you answer
  (never one with a picture); "show me" uncovers one.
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
| `strip.py`, `menu.py`, `pip/` | the strip, the menu, Pip |
| `page.js` | on the card's page: the word being read, the cover |

`said/words.txt.gz` and `two.txt` are made by `poc/tools/pronunciations.py` from misaki (hexgrad, Apache 2.0) and Wiktionary
(by way of wiki-pronunciation-dict, CC BY-SA 3.0), so `words.txt.gz` is CC BY-SA 3.0. The rest of `said/` is written by hand.
A word in none of them is guessed by eSpeak NG (GPL, in the helper's own Python, not in this package).

Tests: `python3 poc/tests/test_out_loud.py`; `poc/tests/out_loud_anki.py` runs it all in real Anki with recordings for a
microphone. CI runs neither.

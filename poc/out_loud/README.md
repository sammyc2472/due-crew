# Out loud

Verbal reviews on Anki's own review screen: Pip reads the card, you answer, it's graded there and then. A test add-on
beside Due Crew, meant to move into it.

Open a deck, then Tools › Out loud › Start (Control-Option-A on a Mac). The first start downloads the voice and the
recognizer (about 850 MB) into a folder outside Anki; Tools › Out loud › Remove Pip's voice deletes it. After that nothing
said and nothing on a card leaves the computer, and what is said is never written to a file, but for the wording you had
counted or taken back (`user_files/learned.json`).

- A short answer is judged: right is Good, right after a nudge is Hard, a miss is Again. Close enough to doubt, it asks.
- A long answer, or with "I'll grade" on, is read out and you say the grade.
- Each word lights up on the card as Pip says it. Or Hide cards, in the strip: the card stays covered till you answer
  (never one with a picture); "show me" uncovers one.
- "Hang on", "say that again", "skip", "make that hard", "I had it", "undo", "stop". Space and 1 to 4 work as always.

| File | What |
|---|---|
| `session.py` | the review screen: hooks, grades, undo |
| `flow.py`, `judge.py`, `speech.py` | one card's conversation, is it right, what is read (pure) |
| `engine.py`, `worker.py`, `sounds.py` | the helper process: Kokoro speaks, Whisper listens, how drug names are said |
| `voice_setup.py` | the helper's own Python, once |
| `strip.py`, `menu.py`, `pip/` | the strip, the menu, Pip |
| `page.js` | on the card's page: the word being read, the cover |

Tests: `python3 poc/tests/test_out_loud.py`; `poc/tests/out_loud_anki.py` runs it all in real Anki with recordings for a
microphone. CI runs neither.

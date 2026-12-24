"""Pip's voice and ears: a program of its own, in its own Python, that the add-on starts and talks to.

One JSON object a line on stdin and stdout. Nothing here opens a network connection (voice_setup.py has put the
models on disk). What is said is written nowhere, but for a person who has asked for a log (log.py): then to the file named in "clip".

  in   {"id", "do": "say", "text", "lean", "names"}       which words to lean on; its abbreviations, in full
       {"id", "do": "listen", "answers", "hints", "limit", "extra"}
       with "clip": a file for the recording of it, for the log; the answer then says how it was heard, too ("how")
       with "word": a long word that is the whole answer, listened to for where its weight falls
       with "first": say that first, listening over it when only the person can hear it (headphones)
       {"id", "do": "same" or "how_much", "question", "answer", "said"}     the Mac's own model, if there is one
       {"do": "said", "words": {word: sounds like}}      the person's own corrections
       {"do": "ready", "text"}      make this recording ahead of time; or "word", for that listening
       {"do": "tone", "grade"}      {"do": "hush"}      {"do": "voice", "name", "speed"}
       {"do": "rest"}               let go of the microphone till the next listen      {"do": "bye"}
  out  {"hearing": id, "text"}      what a "listen" has heard so far
       {"words": id, "at": [[which word, seconds from now], ...]}       as a sentence of a "say" starts
       {"turn": id}                     Pip has finished, it's the person's
       {"id", "thought"}                "yes", "no", ["part", what was missing], ... or null
       {"id", "done": true}         {"id", "heard": text or null, "after": seconds of quiet before it, "off": how "word" goes, if it was said wrong}
       {"status": text}             {"up": true, "mic", "speaker"}       {"error": text}       {"level": 0 to 1}
"""
import json
import os
import queue
import re
import sys
import threading
import time
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import judge    # noqa: E402
import lexicon  # noqa: E402
import sounds   # noqa: E402
import stumble  # noqa: E402
import think    # noqa: E402
import voice_setup  # noqa: E402

RATE = 16000             # what the recognizer hears
VOICE_RATE = 24000       # what the voice speaks
FRAME = 512              # the speech detector's step at 16 kHz
BREATH = 0.2             # quiet this long: try what was said, and take it if it's the answer
SHORT_PAUSE = 0.45       # and if it's one of the words that do something, or a grade: "stop" could still be "stop codon"
LONG_PAUSE = 1.1         # quiet this long: they've finished
LONGEST = 25             # seconds in one answer

_out = threading.Lock()


def tell(**msg):
    with _out:
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()


# ---- the models

def _field(number, body):
    """One length-delimited protobuf field."""
    size, n = b"", len(body)
    while n > 127:
        size, n = size + bytes([n & 127 | 128]), n >> 7
    return bytes([number << 3 | 2]) + size + bytes([n]) + body


def timed(model):
    """The voice's file, also handing over how long it gives each sound: it works that out on the way and keeps it to itself.
    Protobuf merges a second `graph` into the first, so this only adds a node (a copy, named "duration") and an output."""
    node = _field(1, b"/encoder/Clip_output_0") + _field(2, b"duration") + _field(4, b"Identity")
    return model + _field(7, _field(1, node) + _field(12, _field(1, b"duration")))


class Voice:
    def __init__(self, folder):
        import onnxruntime
        from kokoro_onnx import Kokoro
        voices = os.path.join(folder, "voices-v1.0.bin")
        with open(os.path.join(folder, voice_setup.VOICE), "rb") as f:
            model = f.read()
        try:
            session = onnxruntime.InferenceSession(timed(model), providers=["CPUExecutionProvider"])
            session._model_path = folder
            self.model = Kokoro.from_session(session, voices)
        except Exception:   # noqa: BLE001 - no word lights up, and the voice is the same
            self.model = Kokoro(os.path.join(folder, voice_setup.VOICE), voices)
        self.name, self.speed = "af_heart", 1.0
        self.kept = OrderedDict()
        self.lock = threading.Lock()

    def guess(self, text):
        return self.model.tokenizer.phonemize(text, "en-us")

    def make(self, text, lean=(), names=None):
        """(the sound, when each word of `text.split()` starts, in seconds: empty if that isn't known)"""
        import numpy as np
        key = (self.name, self.speed, text, *lean, *sorted((names or {}).items()))
        with self.lock:
            if key in self.kept:
                self.kept.move_to_end(key)
                return self.kept[key]
            audio, _, spans = self.model.create_timed(sounds.phonemes(text, self.guess, lean, names), voice=self.name, speed=self.speed, is_phonemes=True)
            starts = word_starts([sounds.phonemes(w, self.guess, (), names) for w in text.split()], spans)
            audio = (audio / max(1e-6, float(np.abs(audio).max())) * 0.8).astype("float32")
            self.kept[key] = audio, starts
            while len(self.kept) > 60:
                self.kept.popitem(last=False)
            return audio, starts


def word_starts(words, spans):
    """`words`: each word's sounds on its own. `spans`: the sounds as spoken together, with their times. Together they run
    on ("of the" is one), so each word is put where its share of the sounds falls, at the nearest gap if one is near."""
    if not spans:
        return []
    total, line = sum(max(1, len(w)) for w in words), "".join(s.phoneme for s in spans)
    gaps = [0] + [i + 1 for i, c in enumerate(line) if c == " " and i + 1 < len(line)]
    out, done = [], 0
    for w in words:
        at = done / total * len(line)
        near = min(gaps, key=lambda g: abs(g - at))
        out.append(round(spans[near if abs(near - at) <= 4 else min(int(at), len(spans) - 1)].start, 2))
        done += max(1, len(w))
    return out


class Ears:
    def __init__(self, folder):
        import faster_whisper.transcribe as inside
        from faster_whisper import WhisperModel
        from faster_whisper.vad import get_vad_model
        self.model = WhisperModel(os.path.join(folder, voice_setup.EARS), device="cpu", compute_type="int8", cpu_threads=max(4, (os.cpu_count() or 4) // 2),
                                  num_workers=2)      # the words so far, and the answer, side by side
        self.detector = get_vad_model()
        # Whisper always listens to 30 seconds, mostly padding here. Most answers fit in 7, the rest in 15: that is where the
        # speed is, and 340 test answers were heard as well (docs/history). (faster-whisper is pinned in voice_setup.py, since this reaches inside it.)
        whole = inside.pad_or_trim
        inside.pad_or_trim = lambda a, length=3000, *, axis=-1: whole(a, self.window.frames, axis=axis)
        self.window = threading.local()
        from faster_whisper.tokenizer import Tokenizer
        self.letters = Tokenizer(self.model.hf_tokenizer, True, task="transcribe", language="en")
        encode = self.model.encode

        def kept(features):
            self.window.sound = encode(features)
            return self.window.sound
        self.model.encode = kept

    def speaking(self, audio):
        """How sure the detector is, for each 32 ms of `audio`."""
        n = len(audio) // FRAME * FRAME
        return self.detector(audio[-n:]).ravel() if n else []

    def text(self, audio, hints, about=""):
        """The recognizer is told the words this card expects. In tests that put right the drug names it mangled and
        never turned a wrong answer into the right one. `about`: the question, to tell it what the talk is of."""
        seconds = len(audio) / RATE
        self.window.frames = 700 if seconds < 6.5 else 1500 if seconds < 14 else 3000
        twins = [t for h in hints for t in judge.twins(h)]
        parts, _ = self.model.transcribe(
            audio, language="en", beam_size=1, temperature=0, without_timestamps=True, condition_on_previous_text=False,
            hotwords=", ".join([*hints[:24], *twins[:6]]) or about[:300] or None)
        said = " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.85)
        if twins and len(said.split()) < 9:
            said = self._which(said)
        # What it writes when there was only a cough or a door.
        return "" if re.sub(r"\W+", " ", said).strip().lower() in ("thank you", "thanks for watching", "you", "bye") else said

    def _which(self, said):
        """`said`, or it with a word turned into its twin (hypokalemia, hyperkalemia), whichever the sound fits better with no
        hint at all. A hint alone had the opposite of the answer taken for it half the time."""
        import numpy as np
        ways = [said, *judge.twins(said)[:3]]
        if len(ways) == 1:
            return said
        fits = []
        for way in ways:
            spelled = self.letters.encode(" " + way.rstrip(".?! "))
            found = self.model.model.align(self.window.sound, self.letters.sot_sequence, [spelled], self.window.frames)[0]
            fits.append(float(np.log(np.maximum(found.text_token_probs, 1e-9)).sum()))
        return ways[int(np.argmax(fits))]


# ---- the microphone and speaker

class Sound:
    """The computer's own. With Bluetooth earphones it listens on the computer's microphone, since using theirs drops
    their sound to phone-call quality."""

    def __init__(self):
        import sounddevice as sd
        self.sd = sd
        self.heard = queue.Queue()
        self.on = False
        self.alive = False       # a Mac that hasn't allowed the microphone hands over perfect silence
        self.stop = threading.Event()
        mic, speaker = sd.query_devices(kind="input"), sd.query_devices(kind="output")
        device = None
        if mic["name"] == speaker["name"] or re.search(r"airpods|headset|buds|beats|bluetooth", mic["name"], re.I):
            for i, d in enumerate(sd.query_devices()):
                if d["max_input_channels"] and re.search(r"macbook|built-in|internal|imac|studio display", d["name"], re.I):
                    device, mic = i, d
                    break
        self.names = (mic["name"], speaker["name"])
        # Only then can someone talk over Pip and be heard: through a speaker, Pip would answer its own cards.
        self.private = bool(re.search(r"airpods|headphone|headset|earphone|earpods|buds|beats", speaker["name"], re.I))
        self.rate = RATE
        try:
            self.mic = sd.InputStream(samplerate=RATE, channels=1, dtype="float32", device=device, blocksize=FRAME, callback=self._take)
        except sd.PortAudioError:
            self.rate = int(mic["default_samplerate"])
            self.mic = sd.InputStream(samplerate=self.rate, channels=1, dtype="float32", device=device,
                                      blocksize=int(FRAME * self.rate / RATE), callback=self._take)
        self.mic.start()

    def _take(self, data, _frames, _time, _status):
        if self.on:
            self.heard.put(data[:, 0].copy())

    def listen(self, on):
        while not self.heard.empty():
            self.heard.get_nowait()
        self.on = on
        if on and not self.mic.active:
            self.mic.start()

    def rest(self):
        """Lets go of the microphone till the next listen."""
        self.mic.stop()

    def take(self):
        import numpy as np
        block = self.heard.get(timeout=0.5)
        self.alive = self.alive or bool(block.any())
        if self.rate == RATE:
            return block
        width = max(1, round(self.rate / RATE))
        smooth = np.convolve(block, np.ones(width) / width, "same")
        return np.interp(np.arange(0, len(block), self.rate / RATE), np.arange(len(block)), smooth).astype("float32")

    def play(self, audio, began=lambda late: None):
        """Plays to the end, or till hushed. `began(late)`: it starts, and is heard `late` seconds from now."""
        self.stop.clear()
        with self.sd.OutputStream(samplerate=VOICE_RATE, channels=1, dtype="float32") as out:
            began(out.latency)
            for i in range(0, len(audio), 1200):
                if self.stop.is_set():
                    out.abort()
                    return
                out.write(audio[i:i + 1200].reshape(-1, 1))

    def hush(self):
        self.stop.set()


# ---- the work

class Worker:
    def __init__(self, voice, ears, sound):
        self.voice, self.ears, self.sound = voice, ears, sound
        self.stumble = stumble.Stumble(voice, ears)
        self.after, self.off = 0.0, ""       # of the last answer
        self.took = None         # and for the log: (its sound, each way it was heard, seconds from its end to here)
        self.mind = think.Mind(sys.argv[1]) if len(sys.argv) > 1 else None
        self.todo = queue.Queue()
        self.ahead = queue.Queue()
        self.hearing = threading.Lock()
        self.so_far = ""         # the last words shown
        self.cut_in = None       # the message Pip was talking over when the person began
        self.now = 0             # goes up at every hush: work begun before it is dropped
        threading.Thread(target=self._prepare, daemon=True).start()

    def take(self, msg):
        """From the reading thread: a hush can't wait behind what it is hushing."""
        do = msg.get("do")
        if do == "hush":
            self.now += 1
            self.sound.hush()
        elif do == "ready":
            self.ahead.put((msg.get("text"), msg.get("word"), msg.get("names")))
        else:
            self.todo.put((self.now, msg))

    def run(self):
        while True:
            now, msg = self.todo.get()
            do = msg.get("do")
            if do == "bye":
                return
            if do == "voice":
                self.voice.name, self.voice.speed = msg["name"], min(2.0, max(0.5, float(msg.get("speed") or 1)))
                continue
            if do == "said":
                lexicon.mine = {w.lower(): sounds.respelled(like, self.voice.guess) for w, like in msg["words"].items()}
                self.voice.kept.clear()
                continue
            if do == "rest":
                self.sound.rest()
                continue
            if now != self.now:
                continue
            try:
                if do == "say":
                    self.say(msg, now)
                    out = {"done": True, **({"how": self._read(msg)} if msg.get("log") else {})}
                elif do == "tone":
                    self.sound.play(tone(msg["grade"]))
                    continue
                elif do in ("same", "how_much"):
                    out = {"thought": getattr(self.mind, do)(msg["question"], msg["answer"], msg["said"]) if self.mind else None}
                else:
                    self.after, self.off, self.took = 0.0, "", None
                    out = {"heard": self.listen(msg, now)}
                    out.update(after=round(self.after, 1), off=self.off)
                    if msg.get("clip"):
                        out["how"] = self._heard(msg)
            except Exception as e:   # noqa: BLE001 - said on screen, and the next card still works
                tell(error=f"{type(e).__name__}: {e}")
                out = {"done": True} if do == "say" else {"thought": None} if do in ("same", "how_much") else {"heard": None}
            if now == self.now:
                tell(id=msg.get("id"), **out)

    def _read(self, msg, text=None):
        """For the log: how a card was read, in words and in sounds."""
        text = text or msg["text"]
        with self.voice.lock:
            return {"words": sounds.in_full(text, msg.get("names")), "sounds": sounds.phonemes(text, self.voice.guess, msg.get("lean") or (), msg.get("names"))}

    def _heard(self, msg):
        """For the log: each way the answer was heard, how long after it ended that was, and its recording, written while the next thing goes on."""
        took, out = self.took, {"mind": bool(self.mind and self.mind.proc)}
        if took:
            audio, tries, wait = took
            out.update(tries=tries, wait=round(wait, 2), seconds=round(len(audio) / RATE, 1))
            threading.Thread(target=_write, args=(msg["clip"], audio), daemon=True).start()
        if msg.get("first"):
            out["read"] = self._read(msg, msg["first"])
        return out

    def _first(self, msg, now, over):
        """Says what comes before the listening. `over`: set when that's done."""
        try:
            self.say(dict(msg, text=msg["first"]), now)
        except Exception as e:   # noqa: BLE001 - as in `run`
            tell(error=f"{type(e).__name__}: {e}")
        finally:
            over.set()
            if now == self.now:
                tell(turn=msg.get("id"))

    def say(self, msg, now):
        """A long card is spoken sentence by sentence, the next one made while the last plays. As each starts, when each
        of its words will be heard."""
        parts, before = pieces(msg["text"]), 0
        for i, part in enumerate(parts):
            audio, starts = self.voice.make(part, msg.get("lean") or (), msg.get("names"))
            if now != self.now or self.cut_in == msg.get("id"):
                return
            if i + 1 < len(parts):
                self.ahead.put((parts[i + 1], msg.get("lean") or (), msg.get("names")))
            self.sound.play(audio, lambda late, at=starts, n=before: at and tell(
                words=msg.get("id"), at=[[n + k, round(t + late, 2)] for k, t in enumerate(at)]))
            before += len(part.split())
            if now != self.now:
                return

    def _sounds(self, word):
        with self.voice.lock:
            return sounds.phonemes(word, self.voice.guess)

    def _prepare(self):
        """The next readings, and a word's right and wrong ways, while nothing else is wanted."""
        while True:
            text, lean, names = self.ahead.get()
            try:
                if not text:
                    self.stumble.ready(lean, self._sounds(lean))
                    continue
                for part in pieces(text)[:2]:
                    self.voice.make(part, lean, names)
            except Exception:   # noqa: BLE001 - it will be tried again when it's said
                pass

    def listen(self, msg, now):
        """What was said, or None when nothing was for `limit` seconds."""
        import numpy as np
        answers, hints, extra = msg.get("answers") or [], msg.get("hints") or [], msg.get("extra") or []
        asked = msg.get("asked") or ""
        limit = msg.get("limit") or 12
        audio = np.zeros(0, "float32")
        began = ended = None      # in seconds of `audio`
        tried, tries = "", []
        tried_at, frames, shown = 0.0, 0, 0.0

        def heard(text):
            """What the log is told, and `text`."""
            self.took = self._cut(audio, began, ended), [*tries, *([["so far", self.so_far]] if self.so_far else [])], len(audio) / RATE - ended
            return text
        self.so_far = ""
        gone, turn = 0.0, None         # seconds let go of, and when it became the person's turn
        over = threading.Event()
        if msg.get("first"):
            talking = threading.Thread(target=self._first, args=(msg, now, over), daemon=True)
            talking.start()
            if not self.sound.private:
                talking.join()
                if now != self.now:
                    return None
        else:
            over.set()
        self.sound.listen(True)
        try:
            while now == self.now:
                try:
                    audio = np.concatenate([audio, self.sound.take()])
                except queue.Empty:
                    continue
                frames += 1
                if turn is None and over.is_set():
                    turn = gone + len(audio) / RATE
                if frames % 3:
                    continue
                at = len(audio) / RATE
                sure = self.ears.speaking(audio[-RATE:])
                if len(sure) and max(sure[-6:]) > 0.5:
                    if began is None:
                        began = at - 0.2
                        self.after = max(0.0, gone + began - (gone + began if turn is None else turn))
                    ended = at
                if began is not None and not over.is_set() and ended - began > 0.45:
                    # They've started: Pip stops, as anyone would.
                    self.cut_in = msg.get("id")
                    self.sound.hush()
                if began is None:
                    if not over.is_set():
                        limit = max(limit, at + (msg.get("limit") or 12))
                    if at > 3 and not self.sound.alive:
                        tell(error="No sound from the microphone. Allow Anki in System Settings › Privacy & Security › "
                                   "Microphone, then start again.", fatal=True)
                        return None
                    if at > limit:
                        return None
                    if at > 3:        # keep a little before the first word, not the whole wait
                        cut = len(audio) - RATE
                        audio, limit, gone = audio[cut:], limit - cut / RATE, gone + cut / RATE
                    continue
                quiet = at - ended
                if quiet < 0.2 and at - began > 0.5 and at - shown > 0.4 and not self.hearing.locked():
                    shown = at
                    threading.Thread(target=self._so_far, args=(msg.get("id"), self._cut(audio, began, at), now, asked), daemon=True).start()
                if quiet >= BREATH and tried_at != ended:
                    tried, tried_at = self.ears.text(self._cut(audio, began, ended), hints), ended
                    tries.append(["expecting it", tried])
                    if answers and judge.verdict(tried, answers, extra, asked) == "right":
                        self._weighed(msg, tried, self._cut(audio, began, ended), answers, asked)
                        return heard(tried)
                    if answers and self.mind and tried and not judge.command(tried) and not judge.thinking(tried):
                        self.mind.ahead(asked, " and ".join(answers), tried)      # thinking while they finish, so there's no wait after
                if quiet >= SHORT_PAUSE and tried_at == ended and (judge.command(tried) or not answers and judge.grade(tried)):
                    return heard(tried)
                if quiet >= LONG_PAUSE or at - began > LONGEST:
                    cut = self._cut(audio, began, ended)
                    if tried_at != ended:
                        tried = self.ears.text(cut, hints)
                        tries.append(["expecting it", tried])
                    if answers:
                        # Told what to expect, it can drop the words around it: heard once more without.
                        again = self.ears.text(cut, [], asked)
                        tries.append(["not told", again])
                        # A short "skip" is easily lost among the answer's own words.
                        if len(again.split()) < 4 and judge.command(self.so_far):
                            again = self.so_far
                        if judge.command(again) and judge.verdict(tried, answers, extra, asked) != "right":
                            return heard(again)
                        if not judge.other_one(tried, answers):
                            tried = best((tried, again, f"{again} {tried}"), answers, extra, asked)
                    if tried:
                        self._weighed(msg, tried, cut, answers, asked)
                        return heard(tried)
                    if self.cut_in == msg.get("id"):
                        return "repeat"      # it was a cough: Pip was cut off for nothing, and starts over
                    gone += len(audio) / RATE
                    audio, began, ended = np.zeros(0, "float32"), None, None
            return None
        finally:
            self.sound.listen(False)

    def _weighed(self, msg, tried, audio, answers, asked):
        """Where they put the weight of the word, if it was that word and nothing else."""
        word = msg.get("word")
        if not word or len(tried.split()) != 1 or judge.verdict(tried, answers, asked=asked) != "right":
            return
        with self.hearing:       # not beside the words so far: both would be slower
            how = self._sounds(word)
            if self.stumble.has(word, how):
                got = self.stumble.score(word, how, audio)
                self.off = sounds.shown(how) if got is not None and got < stumble.CLEAR else ""

    def _so_far(self, ident, audio, now, asked):
        """The words so far, while they're still being said. Not told what to expect: it must never show the answer to
        someone who hasn't said it."""
        if not self.hearing.acquire(blocking=False):
            return
        try:
            text = self.ears.text(audio, [], asked)
            if text and now == self.now and not judge.thinking(text):
                self.so_far = text
                tell(hearing=ident, text=text.strip(" ."))
        finally:
            self.hearing.release()

    @staticmethod
    def _cut(audio, began, ended):
        return audio[int(max(0, began - 0.3) * RATE):int((ended + 0.3) * RATE)]


def _write(path, audio):
    """A recording, small (Opus): 5 seconds are some 20 KB."""
    import av
    try:
        with av.open(path, "w", format="ogg") as f:
            to = f.add_stream("libopus", rate=RATE)
            to.codec_context.layout, to.codec_context.bit_rate = "mono", 32000
            sound = av.AudioFrame.from_ndarray((audio.clip(-1, 1) * 32767).astype("int16").reshape(1, -1), format="s16", layout="mono")
            sound.sample_rate = RATE
            fit = av.AudioResampler(format=to.codec_context.format, layout="mono", rate=RATE, frame_size=to.codec_context.frame_size or None)
            for part in fit.resample(sound) + fit.resample(None):
                f.mux(to.encode(part))
            f.mux(to.encode(None))
    except Exception as e:   # noqa: BLE001 - the log goes without it
        print("clip:", type(e).__name__, e, file=sys.stderr)


def best(heard, answers, extra, asked=""):
    """The hearing that does the most for the person, the first of equals."""
    order = ("right", "sounds", "part", "wrong")
    return min(heard, key=lambda t: order.index(judge.verdict(t, answers, extra, asked)))


def pieces(text):
    """Sentences, with short ones kept together. "S. aureus" and "Dr. Smith" aren't the end of one."""
    out = []
    for s in re.split(r"(?<=[.!?;:])(?<!\b[A-Za-z]\.)(?<!\b(?:Dr|vs|St|Mr|Ms|pt)\.)(?<!\b(?:Mrs|gen|e\.g|i\.e|etc|esp|inc|dec|spp)\.)(?<!\bapprox\.)\s+", text.strip()):
        if out and len(out[-1]) < 60:
            out[-1] += " " + s
        elif s:
            out.append(s)
    return out


def tone(grade):
    """Rising for Good and Easy, level for Hard, falling for Again."""
    import numpy as np
    notes = {1: (330, 294), 2: (440, 440), 3: (660, 880), 4: (660, 880, 1100)}[grade]
    t = np.arange(int((0.11 * len(notes) + 0.22) * VOICE_RATE)) / VOICE_RATE
    out = np.zeros_like(t)
    for i, hz in enumerate(notes):
        since = np.maximum(0, t - 0.11 * i)
        out += np.sin(2 * np.pi * hz * since) * np.exp(-since * 14) * np.minimum(1, since * 200)
    return (out * 0.22).astype("float32")


def main():
    folder = sys.argv[1]
    try:
        tell(status="Warming up Pip's voice")
        voice = Voice(folder)
        tell(status="Warming up Pip's ears")
        ears = Ears(folder)
        if os.environ.get("OUT_LOUD_TEST"):
            import fake_sound
            sound = fake_sound.Sound(os.environ["OUT_LOUD_TEST"], RATE, FRAME)
        else:
            sound = Sound()
        voice.make("Ready?")
    except Exception as e:   # noqa: BLE001 - the add-on shows it
        tell(error=f"{type(e).__name__}: {e}", fatal=True)
        return
    w = Worker(voice, ears, sound)
    threading.Thread(target=w.run, daemon=True).start()
    tell(up=True, mic=sound.names[0], speaker=sound.names[1], private=sound.private)
    for line in sys.stdin:
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        if msg.get("do") == "bye":
            break
        w.take(msg)
    # Anki has gone, or said bye: nothing left listening.
    sound.hush()
    time.sleep(0.1)


if __name__ == "__main__":
    main()

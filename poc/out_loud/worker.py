"""Pip's voice and ears: a program of its own, in its own Python, that the add-on starts and talks to.

One JSON object a line on stdin and stdout. Nothing here opens a network connection once the two models are on disk, and
what is said is never written anywhere.

  in   {"id", "do": "say", "text"}
       {"id", "do": "listen", "answers", "hints", "limit", "extra"}
       {"do": "ready", "text"}      make this recording ahead of time
       {"do": "tone", "grade"}      {"do": "hush"}      {"do": "voice", "name"}
       {"do": "rest"}               let go of the microphone till the next listen      {"do": "bye"}
  out  {"words": id, "at": [[which word, seconds from now], ...]}       as a sentence of a "say" starts
       {"id", "done": true}         {"id", "heard": text or null}
       {"status": text}             {"up": true, "mic", "speaker"}       {"error": text}       {"level": 0 to 1}
"""
import hashlib
import json
import os
import queue
import re
import ssl
import sys
import threading
import time
import urllib.request
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import judge   # noqa: E402
import sounds  # noqa: E402

RATE = 16000             # what the recognizer hears
VOICE_RATE = 24000       # what the voice speaks
FRAME = 512              # the speech detector's step at 16 kHz
SHORT_PAUSE = 0.45       # quiet this long: try what was said, and take it if it already settles the card
LONG_PAUSE = 1.1         # quiet this long: they've finished
LONGEST = 25             # seconds in one answer
FILES = {
    "kokoro-v1.0.onnx": ("7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5", 326),
    "voices-v1.0.bin": ("bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", 28),
}
FROM = ("https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/{}",
        "https://sourceforge.net/projects/kokoro-onnx.mirror/files/model-files-v1.0/{}/download")

_out = threading.Lock()


def tell(**msg):
    with _out:
        sys.stdout.write(json.dumps(msg) + "\n")
        sys.stdout.flush()


# ---- the models

def fetch(folder):
    """The voice's two files, checked against the copies this was tested with."""
    import certifi
    trust = ssl.create_default_context()
    trust.load_verify_locations(certifi.where())      # a Python of its own may not find the computer's certificates
    for name, (want, size) in FILES.items():
        path = os.path.join(folder, name)
        if os.path.exists(path):
            continue
        why = ""
        for url in FROM:
            tmp, h, got = path + ".part", hashlib.sha256(), 0
            try:
                with urllib.request.urlopen(url.format(name), timeout=60, context=trust) as r, open(tmp, "wb") as f:
                    while True:
                        block = r.read(1 << 20)
                        if not block:
                            break
                        f.write(block)
                        h.update(block)
                        got += len(block)
                        tell(status=f"Downloading Pip's voice: {got // 1000000} of {size} MB")
                if h.hexdigest() == want:
                    os.replace(tmp, path)
                    break
                why = "the file wasn't the one expected"
            except OSError as e:
                why = str(e)
        else:
            raise RuntimeError(f"Pip's voice didn't download: {why}")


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
        with open(os.path.join(folder, "kokoro-v1.0.onnx"), "rb") as f:
            model = f.read()
        try:
            session = onnxruntime.InferenceSession(timed(model), providers=["CPUExecutionProvider"])
            session._model_path = folder
            self.model = Kokoro.from_session(session, voices)
        except Exception:   # noqa: BLE001 - no word lights up, and the voice is the same
            self.model = Kokoro(os.path.join(folder, "kokoro-v1.0.onnx"), voices)
        self.name = "af_heart"
        self.kept = OrderedDict()
        self.lock = threading.Lock()

    def make(self, text):
        """(the sound, when each word of `text.split()` starts, in seconds: empty if that isn't known)"""
        import numpy as np
        key = (self.name, text)
        with self.lock:
            if key in self.kept:
                self.kept.move_to_end(key)
                return self.kept[key]
            def guess(t):
                return self.model.tokenizer.phonemize(t, "en-us")
            audio, _, spans = self.model.create_timed(sounds.phonemes(text, guess), voice=self.name, speed=1.0, is_phonemes=True)
            starts = word_starts([sounds.phonemes(w, guess) for w in text.split()], spans)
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
        self.model = WhisperModel(os.environ.get("OUT_LOUD_EARS") or "small", device="cpu", compute_type="int8", cpu_threads=max(4, (os.cpu_count() or 4) // 2),
                                  download_root=folder)
        self.detector = get_vad_model()
        # Whisper always listens to 30 seconds, mostly padding here. An answer fits in 15: over twice as fast, and in
        # tests a little better at hearing. (faster-whisper is pinned in voice_setup.py, since this reaches inside it.)
        whole = inside.pad_or_trim
        inside.pad_or_trim = lambda a, length=3000, *, axis=-1: whole(a, self.frames, axis=axis)
        self.frames = 1500

    def speaking(self, audio):
        """How sure the detector is, for each 32 ms of `audio`."""
        n = len(audio) // FRAME * FRAME
        return self.detector(audio[-n:]).ravel() if n else []

    def text(self, audio, hints):
        """The recognizer is told the words this card expects. In tests that put right the drug names it mangled and
        never turned a wrong answer into the right one."""
        self.frames = 1500 if len(audio) < 14 * RATE else 3000
        parts, _ = self.model.transcribe(
            audio, language="en", beam_size=1, temperature=0, without_timestamps=True, condition_on_previous_text=False,
            hotwords=", ".join(hints[:24]) or None)
        said = " ".join(p.text.strip() for p in parts if p.no_speech_prob < 0.85)
        # What it writes when there was only a cough or a door.
        return "" if re.sub(r"\W+", " ", said).strip().lower() in ("thank you", "thanks for watching", "you", "bye") else said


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
        self.todo = queue.Queue()
        self.ahead = queue.Queue()
        self.now = 0             # goes up at every hush: work begun before it is dropped
        threading.Thread(target=self._prepare, daemon=True).start()

    def take(self, msg):
        """From the reading thread: a hush can't wait behind what it is hushing."""
        do = msg.get("do")
        if do == "hush":
            self.now += 1
            self.sound.hush()
        elif do == "ready":
            self.ahead.put(msg["text"])
        else:
            self.todo.put((self.now, msg))

    def run(self):
        while True:
            now, msg = self.todo.get()
            do = msg.get("do")
            if do == "bye":
                return
            if do == "voice":
                self.voice.name = msg["name"]
                continue
            if do == "rest":
                self.sound.rest()
                continue
            if now != self.now:
                continue
            try:
                if do == "say":
                    self.say(msg, now)
                    out = {"done": True}
                elif do == "tone":
                    self.sound.play(tone(msg["grade"]))
                    continue
                else:
                    out = {"heard": self.listen(msg, now)}
            except Exception as e:   # noqa: BLE001 - said on screen, and the next card still works
                tell(error=f"{type(e).__name__}: {e}")
                out = {"done": True} if do == "say" else {"heard": None}
            if now == self.now:
                tell(id=msg.get("id"), **out)

    def say(self, msg, now):
        """A long card is spoken sentence by sentence, the next one made while the last plays. As each starts, when each
        of its words will be heard."""
        parts, before = pieces(msg["text"]), 0
        for i, part in enumerate(parts):
            audio, starts = self.voice.make(part)
            if now != self.now:
                return
            if i + 1 < len(parts):
                self.ahead.put(parts[i + 1])
            self.sound.play(audio, lambda late, at=starts, n=before: at and tell(
                words=msg.get("id"), at=[[n + k, round(t + late, 2)] for k, t in enumerate(at)]))
            before += len(part.split())
            if now != self.now:
                return

    def _prepare(self):
        while True:
            text = self.ahead.get()
            try:
                for part in pieces(text)[:2]:
                    self.voice.make(part)
            except Exception:   # noqa: BLE001 - it will be tried again when it's said
                pass

    def listen(self, msg, now):
        """What was said, or None when nothing was for `limit` seconds."""
        import numpy as np
        answers, hints, extra = msg.get("answers") or [], msg.get("hints") or [], msg.get("extra") or []
        limit = msg.get("limit") or 12
        audio = np.zeros(0, "float32")
        began = ended = None      # in seconds of `audio`
        tried = ""
        tried_at, frames = 0.0, 0
        self.sound.listen(True)
        try:
            while now == self.now:
                try:
                    audio = np.concatenate([audio, self.sound.take()])
                except queue.Empty:
                    continue
                frames += 1
                if frames % 3:
                    continue
                at = len(audio) / RATE
                sure = self.ears.speaking(audio[-RATE:])
                if len(sure) and max(sure[-6:]) > 0.5:
                    began = at - 0.2 if began is None else began
                    ended = at
                if began is None:
                    if at > 3 and not self.sound.alive:
                        tell(error="No sound from the microphone. Allow Anki in System Settings › Privacy & Security › "
                                   "Microphone, then start again.", fatal=True)
                        return None
                    if at > limit:
                        return None
                    if at > 3:        # keep a little before the first word, not the whole wait
                        cut = len(audio) - RATE
                        audio, limit = audio[cut:], limit - cut / RATE
                    continue
                quiet = at - ended
                if quiet >= SHORT_PAUSE and tried_at != ended:
                    tried, tried_at = self.ears.text(self._cut(audio, began, ended), hints), ended
                    if answers and judge.verdict(tried, answers, extra) == "right" or judge.command(tried):
                        return tried
                    if not answers and judge.grade(tried):
                        return tried
                if quiet >= LONG_PAUSE or at - began > LONGEST:
                    cut = self._cut(audio, began, ended)
                    if tried_at != ended:
                        tried = self.ears.text(cut, hints)
                    if answers:
                        # Told what to expect, it can drop the words around it: heard once more without.
                        again = self.ears.text(cut, [])
                        tried = best((tried, again, f"{again} {tried}"), answers, extra)
                    if tried:
                        return tried
                    audio, began, ended = np.zeros(0, "float32"), None, None
            return None
        finally:
            self.sound.listen(False)

    @staticmethod
    def _cut(audio, began, ended):
        return audio[int(max(0, began - 0.3) * RATE):int((ended + 0.3) * RATE)]


def best(heard, answers, extra):
    """The hearing that does the most for the person, the first of equals."""
    order = ("right", "sounds", "part", "wrong")
    return min(heard, key=lambda t: order.index(judge.verdict(t, answers, extra)))


def pieces(text):
    """Sentences, with short ones kept together."""
    out = []
    for s in re.split(r"(?<=[.!?;:])\s+", text.strip()):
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
    os.makedirs(folder, exist_ok=True)
    try:
        fetch(folder)
        tell(status="Warming up Pip's voice")
        voice = Voice(folder)
        tell(status="Warming up Pip's ears (the first time, a 480 MB download)")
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
    tell(up=True, mic=sound.names[0], speaker=sound.names[1])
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

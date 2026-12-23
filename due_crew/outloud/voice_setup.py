"""Puts Pip's voice and ears on this computer, once, when the person asks: two models, and a Python of their own with the
libraries they run on, in a folder outside Anki. Nothing is added to Anki's own Python.

`uv` makes the Python and fetches the libraries. It is used where it already is (Anki's launcher has one); otherwise any
Python 3 on the computer fetches it (a Mac with Apple's command line tools has one)."""
import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time

UP_TO = "2026-12-22"   # no library newer than what this was tested with
NEEDS = ("kokoro-onnx==0.6.1", "faster-whisper==1.2.1", "sounddevice==0.5.6", "certifi")
MARK = "ready-2"       # goes up when anything here changes: it's set up again, keeping the files that are still right
WIN = sys.platform == "win32"
FLAGS = {"creationflags": subprocess.CREATE_NO_WINDOW} if WIN else {}

# Each file: its name here, its size in bytes, its sha256, where it is. Checked against the copies this was tested with.
OURS = "https://github.com/sammyc2472/due-crew/releases/download/pip-voice-1/"      # made by .github/workflows/voice.yml
KOKORO = ("https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/{}", OURS + "{}",
          "https://sourceforge.net/projects/kokoro-onnx.mirror/files/model-files-v1.0/{}/download")
WHOLE = ("https://huggingface.co/Systran/faster-whisper-small/resolve/536b0662742c02347bc0e980a01041f333bce120/{}",)
VOICE = "kokoro-v1.0.fp16.onnx"
VOICE_FILES = (
    (VOICE, 177464787, "c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204", KOKORO),
    ("voices-v1.0.bin", 28214398, "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d", KOKORO),
)
EARS = "ears"          # their folder in models()
EARS_FILES = (         # in 8 bits, as they run; or, when those can't be had, the same ears whole: twice the size, heard with the same
    (("ears/model.bin", 248203797, "ca732cb1379efc49417d028465f543d83a39de2c61f3027678de103dc404ce73", (OURS + "ears-{}",)),
     ("ears/config.json", 2433, "ee4d50dc38d62adc9b80bbbf4f8bf6b7ab0d82b24aa74841e3c2f6433aafa3d7", (OURS + "ears-{}",)),
     ("ears/preprocessor_config.json", 184990, "9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666", (OURS + "ears-{}",)),
     ("ears/tokenizer.json", 2480466, "27fc476bfe7f17299480be2273fc0608e4d5a99aba2ab5dec5374b4482d1a566", (OURS + "ears-{}",)),
     ("ears/vocabulary.json", 1068103, "5ad28279db5e546349708b9a74736e2c018737ac5a600f1048f1f26c99b85b47", (OURS + "ears-{}",))),
    (("ears/model.bin", 483546902, "3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671", WHOLE),
     ("ears/config.json", 2370, "b55496ac7940a7ae47d2c01eab40edfd8701feec1229d9cce3b40014383fb828", WHOLE),
     ("ears/tokenizer.json", 2203239, "fb7b63191e9bb045082c79fd742a3106a12c99513ab30df4a0d47fa6cb6fd0ab", WHOLE),
     ("ears/vocabulary.txt", 459861, "34ce3fe1c5041027b3f8d42912270993f986dbc4bb34cf27f951e34a1e453913", WHOLE)),
)
PYTHON_MB = 100        # the Python and the libraries, about: 95 on a Mac, 125 on Windows
DISK_MB = 1100
UNPACKED_MB = 420      # what those come to on disk, to tell how far they are


class Stopped(Exception):
    """The person stopped it. What's here is kept."""


class Missing(RuntimeError):
    """A file isn't anywhere it should be."""


def home():
    if os.environ.get("OUT_LOUD_HOME"):
        return os.environ["OUT_LOUD_HOME"]          # the tests' own
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    elif WIN:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "Due Crew Voice")


def python():
    return os.path.join(home(), "python", *(("Scripts", "python.exe") if WIN else ("bin", "python")))


def models():
    return os.path.join(home(), "models")


def ready():
    return os.path.exists(os.path.join(home(), MARK)) and os.path.exists(python())


def size():
    """MB to come down on a computer with none of it."""
    return _mb(VOICE_FILES + EARS_FILES[0]) + PYTHON_MB


def parts():
    """What comes down, by name, for the person to read first: (name, its job, MB, what else is in it)."""
    return (("Kokoro 82M", "Pip’s voice, by hexgrad", _mb(VOICE_FILES), ""),
            ("Whisper small", "hears your answers, by OpenAI", _mb(EARS_FILES[0]), ""),
            ("Python 3.12", "runs those two, apart from Anki’s own", PYTHON_MB,
             "ONNX Runtime, CTranslate2, faster-whisper (with Silero VAD), kokoro-onnx, eSpeak NG, NumPy, sounddevice"))


def _mb(files):
    return round(sum(f[1] for f in files) / 1e6)


def free():
    """GB free where it goes."""
    at = home()
    while not os.path.isdir(at) and os.path.dirname(at) != at:
        at = os.path.dirname(at)
    try:
        return shutil.disk_usage(at).free / 1e9
    except OSError:
        return None


def env():
    """Anki's own Python settings must not reach another Python."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "DYLD_", "LD_LIBRARY", "VIRTUAL_ENV", "QT", "UV_"))}


def _find_uv():
    near = [os.environ.get("ANKI_LAUNCHER_UV"), shutil.which("uv"), "~/.local/bin/uv", "/opt/homebrew/bin/uv", "/usr/local/bin/uv",
            os.path.join(home(), "uv", *(("Scripts", "uv.exe") if WIN else ("bin", "uv")))]
    return next((p for p in (os.path.expanduser(n) for n in near if n) if os.path.isfile(p)), None)


def _find_python():
    near = [shutil.which("python3"), "/opt/homebrew/bin/python3", "/usr/local/bin/python3", shutil.which("python")]
    if sys.platform == "darwin" and os.path.isdir("/Library/Developer/CommandLineTools"):
        near.append("/usr/bin/python3")      # without the tools this one only opens Apple's installer
    if "python" in os.path.basename(sys.executable).lower():
        near.insert(0, sys.executable)
    return next((p for p in near if p and os.path.isfile(p)), None)


def _weigh(folder):
    """MB in a folder."""
    total = 0
    for at, _dirs, files in os.walk(folder):
        for name in files:
            try:
                total += os.lstat(os.path.join(at, name)).st_size
            except OSError:
                pass
    return total / 1e6


class Install:
    """In a background thread: `run()`. `tell(done, mb, last)` is how far it is, in MB; `stop()` is from any thread."""

    def __init__(self, tell):
        self.tell, self.halt, self.proc = tell, threading.Event(), None
        self.done = 0.0
        self.mb = size()

    def stop(self):
        self.halt.set()
        proc = self.proc
        if proc and proc.poll() is None:
            proc.kill()

    def _at(self, done, last=False):
        if self.halt.is_set():
            raise Stopped()
        self.tell(min(self.mb, int(done)), self.mb, last)

    def run(self):
        """Raises Stopped, or RuntimeError with what went wrong in words a person can use."""
        os.makedirs(os.path.join(models(), EARS), exist_ok=True)
        self._at(0)
        ears = next((s for s in EARS_FILES if any(self._here(*f[:2]) for f in s)), EARS_FILES[0])       # as they were begun
        self._get(VOICE_FILES + ears)
        self._libraries()
        with open(os.path.join(home(), MARK), "w") as f:
            f.write("\n".join(NEEDS))

    def _get(self, files):
        self.done, self.mb = 0.0, _mb(files) + PYTHON_MB
        self._tidy(files)
        try:
            for name, length, want, places in files:
                self._fetch(name, length, want, places)
                self.done += length / 1e6
        except Missing:
            if files[-1] is EARS_FILES[-1][-1]:
                raise
            self._get(VOICE_FILES + EARS_FILES[-1])

    def _here(self, name, length):
        path = os.path.join(models(), *name.split("/"))
        return os.path.exists(path) and os.path.getsize(path) == length

    def _tidy(self, files):
        """What isn't in this set: an older setup's, or the other ears."""
        keep = {os.path.normpath(os.path.join(models(), *f[0].split("/"))) for f in files if self._here(*f[:2])}
        keep |= {os.path.normpath(os.path.join(models(), *f[0].split("/"))) + ".part" for f in files}
        for at, _dirs, files in os.walk(models()):
            for name in files:
                path = os.path.normpath(os.path.join(at, name))
                if path not in keep:
                    os.remove(path)
        for name in os.listdir(home()):
            if name.startswith("ready-") and name != MARK:
                os.remove(os.path.join(home(), name))

    # ---- the models

    def _fetch(self, name, length, want, places):
        path = os.path.join(models(), *name.split("/"))
        if self._here(name, length):
            self._at(self.done + length / 1e6)
            return
        why, gone = "", 0
        for url in places:
            for _again in range(3):
                try:
                    self._pull(url.format(name.rsplit("/", 1)[-1]), path + ".part", length)
                except OSError as e:           # requests' own errors are these too
                    why = e
                    if getattr(getattr(e, "response", None), "status_code", 0) in (403, 404, 410):
                        gone += 1              # another place may have it
                        break
                    self._rest(2)
                    continue
                if _sha(path + ".part") == want:
                    os.replace(path + ".part", path)
                    return
                os.remove(path + ".part")
                why = "a file came down damaged"
        if gone == len(places):
            raise Missing(f"{name} isn’t where it should be. Please send feedback.")
        print("due crew: out loud:", name, type(why).__name__, why)
        raise RuntimeError(f"{getattr(why, 'strerror', None) or 'The connection was lost'} at {int(self.done)} MB."
                           if isinstance(why, OSError) else "A file came down damaged.")

    def _rest(self, seconds):
        if self.halt.wait(seconds):
            raise Stopped()

    def _pull(self, url, part, length):
        """Carries on from what's here already."""
        import requests
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have >= length:
            return
        with requests.get(url, stream=True, timeout=(15, 60), headers={"Range": f"bytes={have}-"} if have else {}) as r:
            r.raise_for_status()
            if have and r.status_code != 206:
                have = 0
            said = 0.0
            with open(part, "ab" if have else "wb") as f:
                for block in r.iter_content(1 << 18):
                    f.write(block)
                    have += len(block)
                    if self.halt.is_set():
                        raise Stopped()
                    if time.monotonic() - said > 0.3:
                        said = time.monotonic()
                        self._at(self.done + have / 1e6)
        if have < length:
            raise OSError(None, "The connection was lost")

    # ---- the Python they run in

    def _libraries(self):
        uv = _find_uv()
        if not uv:
            py = _find_python()
            if not py:
                raise RuntimeError("This computer has no Python to start from. On a Mac, open Terminal, type xcode-select --install, "
                                   "then try again.")
            self._do([py, "-m", "venv", os.path.join(home(), "uv")])
            self._do([os.path.join(home(), "uv", *(("Scripts", "python.exe") if WIN else ("bin", "python"))), "-m", "pip", "install", "-q", "uv"])
            uv = _find_uv()
        cache = os.path.join(home(), "cache")
        # Its Python lives here too: one of the person's own could go away under it, and Remove takes everything.
        self._do([uv, "venv", "--clear", "--managed-python", "--python", "3.12", "--cache-dir", cache, os.path.join(home(), "python")])
        self._do([uv, "pip", "install", "--python", python(), "--cache-dir", cache, "--exclude-newer", UP_TO, *NEEDS])
        shutil.rmtree(cache, ignore_errors=True)
        self._at(self.mb, True)

    def _do(self, cmd):
        self._at(self.done)
        log = os.path.join(home(), "setup.log")
        with open(log, "w", encoding="utf-8") as out:
            self.proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                         env={**env(), "UV_PYTHON_INSTALL_DIR": os.path.join(home(), "cpython")}, **FLAGS)
            while self.proc.poll() is None:
                self._rest(0.7)
                got = sum(_weigh(os.path.join(home(), n)) for n in ("cache", "cpython"))
                self._at(self.done + PYTHON_MB * min(1, got / UNPACKED_MB), got >= UNPACKED_MB)
        if self.halt.is_set():
            raise Stopped()
        if self.proc.returncode:
            with open(log, encoding="utf-8", errors="replace") as f:
                raise RuntimeError(" ".join(f.read().strip().splitlines()[-4:])[-400:] or f"{os.path.basename(cmd[0])} stopped")


def _sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            block = f.read(1 << 20)
            if not block:
                return h.hexdigest()
            h.update(block)


def remove():
    """Everything it put on this computer. What the person taught Pip stays."""
    shutil.rmtree(home(), ignore_errors=True)

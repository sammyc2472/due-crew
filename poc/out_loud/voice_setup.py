"""Puts Pip's voice and ears on this computer, once: a Python of their own, with the two libraries they run on, in a folder
outside Anki. Nothing is added to Anki's own Python.

`uv` makes the Python and fetches the libraries. It is used where it already is; otherwise any Python 3 on the computer
fetches it (a Mac with Apple's command line tools has one)."""
import os
import shutil
import subprocess
import sys

NEEDS = ("kokoro-onnx==0.6.1", "faster-whisper==1.2.1", "sounddevice==0.5.6", "certifi")
MARK = "ready-1"       # goes up when NEEDS or the Python changes: the next start sets it up again
WIN = sys.platform == "win32"
FLAGS = {"creationflags": subprocess.CREATE_NO_WINDOW} if WIN else {}


def home():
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


def env():
    """Anki's own Python settings must not reach another Python."""
    return {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "DYLD_", "LD_LIBRARY", "VIRTUAL_ENV", "QT", "UV_"))}


def _run(cmd):
    p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                       env=env(), **FLAGS)
    if p.returncode:
        raise RuntimeError(" ".join(p.stdout.strip().splitlines()[-4:])[-500:] or f"{os.path.basename(cmd[0])} stopped")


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


def install(status):
    """In a background thread. `status(text)` is what to show meanwhile; raises with what went wrong."""
    os.makedirs(home(), exist_ok=True)
    uv = _find_uv()
    if not uv:
        status("Getting the installer")
        py = _find_python()
        if not py:
            raise RuntimeError("This computer has no Python to start from. On a Mac, open Terminal, type xcode-select --install, "
                               "then try again.")
        _run([py, "-m", "venv", os.path.join(home(), "uv")])
        _run([os.path.join(home(), "uv", *(("Scripts", "python.exe") if WIN else ("bin", "python"))), "-m", "pip", "install", "-q", "uv"])
        uv = _find_uv()
    status("Setting up a Python for Pip")
    _run([uv, "venv", "--clear", "--python", "3.12", os.path.join(home(), "python")])
    status("Getting the speech libraries, about 150 MB")
    _run([uv, "pip", "install", "--python", python(), *NEEDS])
    with open(os.path.join(home(), MARK), "w") as f:
        f.write("\n".join(NEEDS))


def remove():
    shutil.rmtree(home(), ignore_errors=True)

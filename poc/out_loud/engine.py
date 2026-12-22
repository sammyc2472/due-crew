"""The helper process (`worker.py`), from Anki's side. Messages come back on the main thread."""
import json
import os
import subprocess
import threading

from . import voice_setup

HERE = os.path.dirname(os.path.abspath(__file__))


class Engine:
    def __init__(self, on_main, on_message, log):
        """`on_main(fn)` runs fn on the main thread; `log`: a file for what the helper prints when it breaks."""
        self.on_main, self.on_message, self.log = on_main, on_message, log
        self.proc = None
        self.closing = False

    def start(self):
        """Sets the voice up first when it isn't here yet, in the background."""
        threading.Thread(target=self._start, daemon=True).start()

    def _tell(self, msg):
        self.on_main(lambda: None if self.closing else self.on_message(msg))

    def _start(self):
        try:
            if not voice_setup.ready():
                voice_setup.install(lambda text: self._tell({"status": text}))
            if self.closing:
                return
            with open(self.log, "w") as err:
                self.proc = subprocess.Popen(
                    [voice_setup.python(), "-I", os.path.join(HERE, "worker.py"), voice_setup.models()], stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", env=voice_setup.env(), **voice_setup.FLAGS)
        except Exception as e:   # noqa: BLE001 - shown in the little window
            self._tell({"error": str(e), "fatal": True})
            return
        if self.closing:
            self.stop()
            return
        for line in self.proc.stdout:
            try:
                self._tell(json.loads(line))
            except ValueError:
                continue
        self._tell({"error": "Pip's helper stopped.", "fatal": True})

    def send(self, **msg):
        if not self.proc or self.proc.poll() is not None:
            return
        try:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            pass

    def stop(self):
        self.closing = True
        if self.proc and self.proc.poll() is None:
            self.send(do="bye")
            try:
                self.proc.stdin.close()
                self.proc.wait(1)
            except (OSError, subprocess.TimeoutExpired):
                self.proc.kill()

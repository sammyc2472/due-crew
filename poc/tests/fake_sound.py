"""A microphone and speaker that are files: each listen hears the next numbered wav in the folder, then quiet."""
import os
import queue
import time
import wave

import numpy as np


class Sound:
    alive = True
    private = bool(os.environ.get("OUT_LOUD_OVER"))       # headphones: the clip begins while Pip is talking
    names = ("fake microphone", "fake speaker")

    def __init__(self, folder, rate, frame):
        self.folder, self.rate, self.frame, self.n = folder, rate, frame, 0
        self.cut = False
        self.left, self.on = np.zeros(0, "float32"), False
        self.rng = np.random.default_rng(1)

    def listen(self, on):
        self.on = on
        if on:
            path = os.path.join(self.folder, f"{self.n}.wav")
            with open(os.path.join(self.folder, "turn.txt"), "w") as f:
                f.write(str(self.n))
            self.n += 1
            self.left = np.zeros(self.rate // 2, "float32")
            if os.path.exists(path):
                with wave.open(path) as w:
                    self.left = np.concatenate([self.left, np.frombuffer(w.readframes(w.getnframes()), "<i2") / 32768]).astype("float32")

    def take(self):
        if not self.on:
            raise queue.Empty
        time.sleep(self.frame / self.rate)
        out = self.rng.normal(0, 0.002, self.frame).astype("float32")
        got = self.left[:self.frame]
        out[:len(got)] += got
        self.left = self.left[self.frame:]
        return out

    def play(self, audio, began=lambda late: None):
        began(0)
        self.cut = False
        end = time.time() + len(audio) / 24000
        while os.environ.get("OUT_LOUD_SLOW") and time.time() < end and not self.cut:       # as long as it really takes
            time.sleep(0.02)
        with open(os.path.join(self.folder, "played.txt"), "a") as f:
            f.write(f"{len(audio)} {'cut' if self.cut else ''}\n")

    def hush(self):
        self.cut = True

    def rest(self):
        pass

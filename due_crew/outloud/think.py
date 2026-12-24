"""Asks the Mac's own model what the word-by-word judge can't tell: is this the same thing said another way, and how much of a
long explanation was there. It only ever suggests: the person says yes or no.

Needs macOS 26, Apple Intelligence on, and Apple's command line tools to build `think.swift` (once, in the background). Without any
of them `ask` answers None, and everything goes on as it does without a model.
"""
import hashlib
import json
import os
import platform
import queue
import shutil
import subprocess
import sys
import threading

import judge

HERE = os.path.dirname(os.path.abspath(__file__))
# The guardrails meant for working on text one already has (cards name drugs, toxins and injuries), then without, for an older SDK.
MODELS = ("SystemLanguageModel(useCase: .general, guardrails: .permissiveContentTransformations)", "SystemLanguageModel.default")

SAME = """You check a student's spoken flashcard answer. Say YES only if it means the same thing as the card's answer: another name, an \
abbreviation, a different word order, a plain-English name, or a speech recognition slip. Say NO for something broader or narrower, an example of it, \
something related, or its opposite. Reply with only YES or NO.

Card: Streptococcus pneumoniae. Student: strep pneumo. YES
Card: beta blockers. Student: metoprolol. NO
Card: myocardial infarction. Student: heart attack. YES
Card: warfarin. Student: an anticoagulant. NO
Card: hypokalemia. Student: high potassium. NO"""
HOW_MUCH = """You compare a student's spoken explanation with a flashcard's answer. Decide whether the student gave its main point. Wording does not \
matter, and extra detail on the card is not needed. Reply in one of these three forms and nothing else:
ALL
PART: the one thing they left out, in under eight words
NONE"""


class Mind:
    def __init__(self, folder):
        self.folder, self.proc, self.out = folder, None, queue.Queue()
        self.lock = threading.Lock()
        self.begun = {}           # what is being thought about already: (question, answer, said) to a box its answer lands in
        threading.Thread(target=self._start, daemon=True).start()

    def _start(self):
        try:
            path = os.environ.get("OUT_LOUD_MIND") or self._built()
            if not path:
                return
            proc = subprocess.Popen([path], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
        except OSError:
            return
        threading.Thread(target=self._read, args=(proc,), daemon=True).start()
        self.proc = proc
        # The first answer loads the model: better now than on a card. If it can't answer this, it isn't there.
        if self.ask(SAME, "Card: aspirin. Student: aspirin.", 20) is None:
            self.stop()

    def _built(self):
        if sys.platform != "darwin" or int(platform.mac_ver()[0].split(".")[0] or 0) < 26:
            return None
        # Without the tools, /usr/bin/swiftc only opens Apple's installer.
        if subprocess.run(["/usr/bin/xcode-select", "-p"], capture_output=True).returncode:
            return None
        with open(os.path.join(HERE, "think.swift"), encoding="utf-8") as f:
            source = f.read()
        path = os.path.join(self.folder, "think-" + hashlib.sha256(source.encode()).hexdigest()[:10])
        if os.path.exists(path):
            return path
        swiftc = shutil.which("swiftc") or "/usr/bin/swiftc"
        for model in MODELS:
            made = os.path.join(self.folder, "main.swift")
            with open(made, "w", encoding="utf-8") as f:
                f.write(source.replace("__MODEL__", model))
            if subprocess.run([swiftc, "-O", made, "-o", path + ".part"], capture_output=True, stdin=subprocess.DEVNULL, timeout=240).returncode == 0:
                os.replace(path + ".part", path)
                return path
        return None

    def _read(self, proc):
        for line in proc.stdout:
            self.out.put(line)

    def ask(self, instructions, prompt, wait):
        """What it said, or None: not there, too slow, or it wouldn't."""
        proc = self.proc
        if not proc or proc.poll() is not None:
            return None
        with self.lock:
            while not self.out.empty():
                self.out.get_nowait()
            try:
                proc.stdin.write(json.dumps({"instructions": instructions, "prompt": prompt, "most": 40}) + "\n")
                proc.stdin.flush()
                said = json.loads(self.out.get(timeout=wait)).get("text")
            except queue.Empty:
                self.stop()         # a late answer would be taken for the next one's
                threading.Thread(target=self._start, daemon=True).start()
                return None
            except (OSError, ValueError):
                return None
        return said.strip() if said else None

    def ahead(self, question, answer, said):
        """Starts on `same` before it's asked for."""
        key = question, answer, judge.words(said)
        if self.proc and self.begun.get("key") != key:
            box = queue.Queue()
            self.begun = {"key": key, "box": box}
            threading.Thread(target=lambda: box.put(self._same(question, answer, said)), daemon=True).start()

    def same(self, question, answer, said):
        """"yes", "no" or None."""
        begun, self.begun = self.begun, {}
        if begun.get("key") == (question, answer, judge.words(said)):
            try:
                return begun["box"].get(timeout=2.5)
            except queue.Empty:
                return None
        return self._same(question, answer, said)

    def _same(self, question, answer, said):
        got = (self.ask(SAME, f"Question: {question}\nCard: {answer}. Student: {said}.", 2.5) or "").upper()
        return "yes" if got.startswith("YES") else "no" if got.startswith("NO") else None

    def how_much(self, question, answer, said):
        """("all" or "none", ""), ("part", what was left out), or None."""
        got = self.ask(HOW_MUCH, f"Question: {question}\nCard: {answer}\nStudent: {said}", 4) or ""
        head, _, left = got.partition(":")
        head = head.strip().lower()
        if head.startswith("part") and 0 < len(left.split()) <= 14:
            return ["part", " ".join(left.split()).strip(" .")]
        return [head, ""] if head in ("all", "none") else None

    def stop(self):
        proc, self.proc = self.proc, None
        if proc:
            proc.kill()

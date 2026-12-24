"""The recordings `try_it.py` plays for a microphone, said by the voice itself: Michael, since Pip is Heart.

    <the helper's python> tools/outloud/record.py <models folder> <folder>      makes clips/, hands/, next/ and pause/ in it"""
import ast
import os
import sys
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "..", "due_crew", "outloud")]
import worker  # noqa: E402


def main(models, out):
    with open(os.path.join(HERE, "try_it.py"), encoding="utf-8") as f:
        kept = {n.targets[0].id: ast.literal_eval(n.value) for n in ast.parse(f.read()).body if isinstance(n, ast.Assign) and "SAID" in n.targets[0].id}
    voice = worker.Voice(models)
    voice.name = "am_michael"
    for name, folder in (("SAID", "clips"), ("HANDS_SAID", "hands"), ("NEXT_SAID", "next"), ("PAUSE_SAID", "pause")):
        said = kept[name]
        os.makedirs(os.path.join(out, folder), exist_ok=True)
        for i, line in said.items() if isinstance(said, dict) else enumerate(said):
            line, quiet = line if isinstance(line, tuple) else (line, 0)
            # "/.../" is sounds, for a word said wrong.
            audio = voice.model.create(line[1:-1], voice=voice.name, speed=1.0, is_phonemes=True)[0] if line[0] == "/" else voice.make(line)[0]
            audio = np.asarray(audio).reshape(-1)
            audio = np.interp(np.arange(0, len(audio), 1.5), np.arange(len(audio)), audio / np.abs(audio).max() * 0.8)
            audio = np.concatenate([np.zeros(int(quiet * 16000)), audio])
            with wave.open(os.path.join(out, folder, f"{i}.wav"), "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes((np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes())


if __name__ == "__main__":
    main(*sys.argv[1:3])

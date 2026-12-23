#!/usr/bin/env python3
"""Out loud's files, made from their makers' own: what due_crew/outloud/voice_setup.py downloads to a person's computer.

    pip install ctranslate2==4.9.4 transformers==5.27.1 torch faster-whisper==1.2.1
    python3 tools/voice_files.py <folder>

The voice is Kokoro 82M (hexgrad, Apache 2.0) as kokoro-onnx has it, in half precision. The ears are OpenAI's Whisper small
(MIT), its weights in 8 bits: that's how they run on a computer anyway, so nothing is lost, and it is half the download.
`.github/workflows/voice.yml` runs this, and puts the folder on the release "pip-voice-1" when a person presses Run."""
import os
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "due_crew", "outloud"))
import voice_setup  # noqa: E402  (the files the add-on expects, and their sums)

WHISPER = "openai/whisper-small"
NOTICE = """The files Due Crew's Out loud downloads, once, to a person's own computer.

kokoro-v1.0.fp16.onnx, voices-v1.0.bin
  Kokoro 82M by hexgrad, Apache License 2.0 (https://www.apache.org/licenses/LICENSE-2.0), exported to ONNX by kokoro-onnx.
ears-*
  Whisper small by OpenAI, MIT License, Copyright (c) 2022 OpenAI. Converted to CTranslate2's format, its weights in 8 bits.
  Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation
  files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy,
  modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
  Software is furnished to do so, subject to the following conditions: The above copyright notice and this permission notice
  shall be included in all copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY
  OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR
  PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
  LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR
  THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""


def main(out):
    os.makedirs(out, exist_ok=True)
    for name, _size, _sum, places in voice_setup.VOICE_FILES:
        urllib.request.urlretrieve(places[0].format(name), os.path.join(out, name))
    ears = out.rstrip("/") + "-ears"
    subprocess.run(["ct2-transformers-converter", "--model", WHISPER, "--output_dir", ears, "--quantization", "int8",
                    "--copy_files", "tokenizer.json", "preprocessor_config.json", "--force"], check=True)
    for name in sorted(os.listdir(ears)):
        os.replace(os.path.join(ears, name), os.path.join(out, "ears-" + name))
    with open(os.path.join(out, "NOTICE.txt"), "w") as f:
        f.write(NOTICE)
    bad = 0
    for name, size, want, _places in voice_setup.VOICE_FILES + voice_setup.EARS_FILES[0]:
        path = os.path.join(out, name.replace("/", "-"))
        got = voice_setup._sha(path)
        bad += got != want
        print("ok " if got == want else "NOT THE ONE THE ADD-ON EXPECTS", got, os.path.getsize(path), size, name)
    sys.exit(bool(bad))


if __name__ == "__main__":
    main(sys.argv[1])

#!/usr/bin/env python3
"""Out loud's files, made from their makers' own: what due_crew/outloud/voice_setup.py downloads to a person's computer.

    pip install ctranslate2==4.9.4 transformers torch faster-whisper==1.2.1
    python3 tools/voice_files.py <folder>

The voice is Kokoro 82M (hexgrad, Apache 2.0) as kokoro-onnx has it, in half precision. The ears are OpenAI's Whisper small
(MIT), its weights in 8 bits: that's how they run on a computer anyway, so nothing is lost, and it is half the download.
`.github/workflows/voice.yml` runs this, and puts the folder on the release "pip-voice-1" when a person presses Run."""
import hashlib
import os
import subprocess
import sys
import urllib.request

WHISPER = "openai/whisper-small"
KOKORO = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
VOICE = {"kokoro-v1.0.fp16.onnx": "c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204",
         "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"}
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


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 20):
            h.update(block)
    return h.hexdigest()


def main(out):
    os.makedirs(out, exist_ok=True)
    for name, want in VOICE.items():
        path = os.path.join(out, name)
        urllib.request.urlretrieve(KOKORO + name, path)
        if sha(path) != want:
            sys.exit(f"{name} isn't the file that was tested: {sha(path)}")
    ears = out.rstrip("/") + "-ears"
    subprocess.run(["ct2-transformers-converter", "--model", WHISPER, "--output_dir", ears, "--quantization", "int8",
                    "--copy_files", "tokenizer.json", "preprocessor_config.json", "--force"], check=True)
    for name in sorted(os.listdir(ears)):
        os.replace(os.path.join(ears, name), os.path.join(out, "ears-" + name))
    with open(os.path.join(out, "NOTICE.txt"), "w") as f:
        f.write(NOTICE)
    for name in sorted(os.listdir(out)):
        path = os.path.join(out, name)
        print(sha(path), os.path.getsize(path), name)


if __name__ == "__main__":
    main(sys.argv[1])

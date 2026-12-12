# What this is built on

- **Cohere Transcribe 2.0 Nano** (Apache 2.0), by Cohere. `models/cohere-nano` is the ONNX version from
  `whisperian/cohere-transcribe-2.0-nano-onnx` at d3beeb71aba1, 482 MB, not in git.
- **OpenWhispr** v1.12.6 (MIT, Copyright (c) 2024 OpenWhispr Team): `betterflow/engine.py` follows its
  `cohereOnnxPipeline.js` and `cohereOnnxWorker.js`. Its licence:

> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and
> associated documentation files (the "Software"), to deal in the Software without restriction, including
> without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
> copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the
> following conditions: The above copyright notice and this permission notice shall be included in all
> copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY
> KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A
> PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
> ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
> OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

- PySide6 (LGPL 3), onnxruntime and sounddevice (MIT), numpy (BSD), pywin32 (PSF).

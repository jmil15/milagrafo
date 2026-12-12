"""Cohere Transcribe 2.0 Nano on the CPU (ONNX). Audio in, text out; nothing leaves the PC.

Feature extraction, chunking and decoding follow OpenWhispr's cohereOnnxPipeline.js and
cohereOnnxWorker.js (MIT, see NOTICE.md), rewritten for numpy.
"""
import json
import os
import re
from pathlib import Path

import numpy as np
import onnxruntime as ort

RATE = 16000
FFT = 512
LAYERS = 4


class Nano:
    def __init__(self, folder: Path):
        self.m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        tok = json.loads((folder / "tokenizer.json").read_text(encoding="utf-8"))
        self.pieces = {i: p for p, i in tok["model"]["vocab"].items()}
        self.special = set()
        for t in tok.get("added_tokens", []):
            self.pieces[t["id"]] = t["content"]
            if t.get("special"):
                self.special.add(t["id"])
        win, mels, bins = self.m["window_size"], self.m["feature_bins"], FFT // 2 + 1
        front = np.fromfile(folder / "frontend.f32", dtype="<f4")
        self.window = front[:win]
        self.mel = front[win:win + mels * bins].reshape(mels, bins)

        def load(name, arena):
            o = ort.SessionOptions()
            o.intra_op_num_threads = min(8, max(2, (os.cpu_count() or 4) // 2))
            o.enable_cpu_mem_arena = arena
            # Do not keep the cores spinning between dictations.
            o.add_session_config_entry("session.intra_op.allow_spinning", "0")
            return ort.InferenceSession(str(folder / name / "model.onnx"), o, providers=["CPUExecutionProvider"])

        self.encoder, self.cache_init, self.decoder = load("encoder", False), load("cache_init", False), load("decoder", True)
        self.transcribe(np.zeros(RATE, np.float32))  # warm up, so the first dictation is not the slow one

    def features(self, a):
        win, hop = self.m["window_size"], self.m["hop_size"]
        frames = len(a) // hop
        x = np.concatenate([a[:1], a[1:] - self.m["preemphasis"] * a[:-1]]).astype(np.float32)
        x = np.pad(x, (win // 2, win))
        idx = np.arange(win)[None, :] + hop * np.arange(frames)[:, None]
        spec = np.fft.rfft(x[idx] * self.window, FFT, axis=1)
        f = np.log((np.abs(spec) ** 2) @ self.mel.T + 2.0 ** -24)
        std = f.std(axis=0, ddof=1) if frames > 1 else 0.0
        f = (f - f.mean(axis=0)) / (std + 1e-5)
        f = np.concatenate([f, np.zeros((1, f.shape[1]))]).astype(np.float32)  # one padding frame, masked out
        mask = np.ones(frames + 1, bool)
        mask[-1] = False
        return f[None], mask[None]

    def split(self, a):
        """Cuts audio over 35 s at the quietest spot near each boundary."""
        top, look, w = self.m["max_chunk_samples"], self.m["boundary_search_samples"], self.m["energy_window_samples"]
        out = []
        while len(a) > top:
            starts = np.arange(top - look, top - w + 1, w)
            cut = int(starts[np.argmin([np.sum(a[s:s + w] ** 2) for s in starts])]) + w // 2
            out.append(a[:cut])
            a = a[cut:]
        return out + [a]

    def text(self, ids):
        raw = b""
        for i in ids:
            if i in self.special or i not in self.pieces:
                continue
            p = self.pieces[i]
            byte = re.fullmatch(r"<0x([0-9A-Fa-f]{2})>", p)
            raw += bytes([int(byte[1], 16)]) if byte else p.replace("\u2581", " ").encode("utf-8")
        return raw.decode("utf-8", errors="replace").strip()

    def _chunk(self, a, prompt):
        if len(a) < self.m["hop_size"] * 2:
            return ""
        f, mask = self.features(a)
        hidden, enc_mask = self.encoder.run(["last_hidden_state", "output.attention_mask"],
                                            {"input_features": f, "input.attention_mask": mask})
        names = [o.name for o in self.cache_init.get_outputs()]
        cross = self.cache_init.run(names, {"encoder_outputs.last_hidden_state": hidden, "encoder_outputs.attention_mask": enc_mask})
        feed = {"input." + n: v for n, v in zip(names, cross)}
        feed["encoder_outputs.attention_mask"] = enc_mask
        own = [f"cache.self_attention_cache.layers.{n}.{k}" for n in range(LAYERS) for k in ("keys", "values")]
        for n in own:
            feed["input." + n] = np.zeros((1, 4, 0, 128), np.float32)
        outs = ["logits"] + ["output." + n for n in own]

        def step(token):
            feed["decoder_input_ids"] = np.array([[token]], np.int64)
            r = self.decoder.run(outs, feed)
            for n, v in zip(own, r[1:]):
                feed["input." + n] = v
            return int(r[0].argmax())

        for t in prompt:
            nxt = step(t)
        ids = []
        while nxt != self.m["eos_token_id"] and len(ids) < self.m["max_length"] - len(prompt):
            ids.append(nxt)
            nxt = step(nxt)
        return self.text(ids)

    def transcribe(self, a, language="en", style="clean"):
        prompt = self.m["prompts"].get(language, self.m["prompts"]["auto"])[style]
        return " ".join(t for t in (self._chunk(c, prompt) for c in self.split(a)) if t)

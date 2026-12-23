"""Downloads the speech model into models/cohere-nano and checks every byte. Does nothing if it is already there."""
import gzip
import hashlib
import json
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

FROM = "https://huggingface.co/whisperian/cohere-transcribe-2.0-nano-onnx/resolve/d3beeb71aba1920e59e2e3b83ecae8a5501c42bf/"
MANIFEST = "ab3f434734deb2dcaa79f08d1100abe6800c309ec5635a6781126f15728ba0a6"
TO = Path(__file__).resolve().parent.parent / "models" / "cohere-nano"
BLOCK = 2 ** 20


def check(data, sha256, name):
    if hashlib.sha256(data).hexdigest() != sha256:
        sys.exit(f"{name} is not the file it should be")
    return data


def get(name):
    with urllib.request.urlopen(FROM + name, timeout=60) as r:
        return r.read()


def unshuffle(data):
    """See FORMAT.md of the model: each block holds all first bytes of its 4-byte words, then all second bytes, and so on."""
    out = []
    for at in range(0, len(data), BLOCK):
        b = np.frombuffer(data, np.uint8, min(BLOCK, len(data) - at), at)
        p = len(b) // 4
        out += [b[:4 * p].reshape(4, p).T.tobytes(), b[4 * p:].tobytes()]
    return b"".join(out)


def fetch(item):
    name, f = item
    to = TO / name
    if to.is_file() and hashlib.sha256(to.read_bytes()).hexdigest() == f["sha256"]:
        return
    data = check(get(f["asset"]), f["asset_sha256"], f["asset"])
    if f["encoding"] != "raw":
        data = check(unshuffle(gzip.decompress(data)), f["sha256"], name)
    to.parent.mkdir(parents=True, exist_ok=True)
    to.write_bytes(data)


def main():
    manifest = check(get("manifest.json"), MANIFEST, "manifest.json")
    TO.mkdir(parents=True, exist_ok=True)
    (TO / "manifest.json").write_bytes(manifest)
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, json.loads(manifest)["files"].items()))


if __name__ == "__main__":
    main()

"""Exact transcripts: every word as it was said, by cohere-nano on a server of your own (`gateway` in config.json)."""
import http.client
import io
import json
import secrets
import shutil
import subprocess
import wave
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np

from .engine import RATE

PAUSE, LONG = 1.5, 45       # seconds: a pause this long starts a new paragraph; past LONG the next sentence does


class Failed(Exception):
    """Something the person can act on; the message is meant to be shown."""

    def __init__(self, why, status=502):
        super().__init__(why)
        self.status = status        # for the local address: 400 if the request was wrong, 502 if the server is the problem


def decode(path):
    """Any recording or video as 16 kHz mono, 16 bit. ffmpeg reads the file itself: phones write the index
    of an .m4a or .mp4 at the end, which cannot be read from a stream (the server would refuse it)."""
    # A Mac program opened from the Finder does not see where Homebrew puts things.
    ffmpeg = shutil.which("ffmpeg") or shutil.which("ffmpeg", path="/opt/homebrew/bin:/usr/local/bin")
    if not ffmpeg:
        raise Failed("ffmpeg is not installed")
    # Files only: a playlist posing as a recording must not make ffmpeg fetch things from the network.
    r = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-i", f"file:{path}", "-map", "0:a:0",
                        "-f", "s16le", "-ac", "1", "-ar", str(RATE), "pipe:1"],
                       capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode or not r.stdout:
        raise Failed("There is no sound in this file that can be read", 400)
    return np.frombuffer(r.stdout, np.int16)


def _key(cfg):
    try:
        # Without any line breaks: http.client would repeat a key containing one in its error message.
        key = "".join(Path(cfg["gateway_key_file"]).read_text(encoding="utf-8-sig").split())
    except (OSError, UnicodeDecodeError):
        key = ""
    if not key.isascii() or not key:
        raise Failed("The key file for the transcription server cannot be read")
    return key


def transcribe(pcm, cfg, language=None):
    """What was said in 16 bit sound: {"text", "duration", "words": [{"word", "start", "end"}]}."""
    wav = io.BytesIO()
    with wave.open(wav, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    mark = secrets.token_hex(16)
    fields = {"model": "cohere-nano", "response_format": "verbose_json", "language": language or cfg["language"]}
    head = "".join(f'--{mark}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n' for k, v in fields.items())
    head += f'--{mark}\r\nContent-Disposition: form-data; name="file"; filename="sound.wav"\r\nContent-Type: audio/wav\r\n\r\n'
    body = [head.encode(), wav.getbuffer(), f"\r\n--{mark}--\r\n".encode()]
    headers = {"Authorization": "Bearer " + _key(cfg), "Content-Type": "multipart/form-data; boundary=" + mark,
               "Content-Length": str(sum(len(b) for b in body))}
    at = urlsplit(cfg["gateway"])
    link = http.client.HTTPConnection(at.hostname, at.port or 80, timeout=10)
    try:
        link.connect()
        link.sock.settimeout(900)       # it may have to unload another model first, and a meeting takes a while
        link.request("POST", at.path.rstrip("/") + "/v1/audio/transcriptions", body, headers)
        r = link.getresponse()
        status, answer = r.status, r.read()
    except (OSError, http.client.HTTPException):
        raise Failed("The transcription server does not answer") from None
    finally:
        link.close()
    if status == 401:
        raise Failed("The transcription server did not accept the key")
    try:
        data = json.loads(answer)
    except ValueError:
        data = {}
    if status != 200 or not isinstance(data, dict) or "text" not in data:
        why = data.get("detail") if isinstance(data, dict) else None
        raise Failed(f"The transcription server answered {status}" + (f": {str(why)[:200]}" if why else ""), 400 if status == 400 else 502)
    return data


def clock(s):
    return f"{int(s) // 3600}:{int(s) // 60 % 60:02}:{int(s) % 60:02}"


def paragraphs(said, fix=lambda text: text):
    """The transcript with the time in front of each paragraph. No word is ever lost: if the timed words
    are not the same as the text, the text is given as it is. fix: the person's own word fixes."""
    words, text = said.get("words") or [], said["text"].strip()
    if not words or " ".join(w["word"] for w in words).split() != text.split():
        return fix(text)
    out, start, last = [[]], words[0]["start"], words[0]["end"]
    times = [start]
    for w in words:
        ended = out[-1] and out[-1][-1][-1:] in ".?!"
        if out[-1] and (w["start"] - last >= PAUSE or ended and w["start"] - start >= LONG):
            out.append([])
            start = w["start"]
            times.append(start)
        out[-1].append(w["word"].strip())
        last = w["end"]
    return "\n\n".join(f"[{clock(t)}] {fix(' '.join(p))}" for t, p in zip(times, out))


def save(recording, text):
    """Next to the recording, under a name that is not taken. Never replaces a file."""
    recording, n = Path(recording), 1
    while True:
        to = recording.with_name(recording.stem + (f" ({n})" if n > 1 else "") + ".txt")
        try:
            with open(to, "x", encoding="utf-8") as f:
                f.write(text + "\n")
            return to
        except FileExistsError:
            n += 1

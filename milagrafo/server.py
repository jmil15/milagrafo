"""The local address for other programs on this PC: sound in, text out, or listen to the microphone.

Reachable from this PC only, and not by web pages. A page open in the browser can send requests to
127.0.0.1 too, but the browser marks them (Origin, Sec-Fetch-Site) and the page cannot take the marks off.
A page that points its own name at 127.0.0.1 is caught by that name in Host."""
import json
import logging
import os
import re
import select
import socket
import tempfile
import threading
from socketserver import TCPServer
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

from . import exact
from .audio import MAX_SECONDS, is_silent

log = logging.getLogger("milagrafo")
MAX_BODY = 500 * 2 ** 20
QUICK, EXACT = "dictation", "cohere-nano"       # on this PC, fillers left out; on the gateway, every word


class Refused(Exception):
    def __init__(self, status, why):
        super().__init__(why)
        self.status = status


class Ask:
    """One request to listen. The program's window does the recording and fills in the sound or the problem."""

    def __init__(self, seconds, silence):
        self.seconds, self.silence = seconds, silence
        self.heard, self.sound, self.problem, self.over = None, None, None, threading.Event()

    def give(self, sound):
        self.sound = sound
        self.over.set()

    def fail(self, status, why):
        self.problem = Refused(status, why)
        self.over.set()

    def ended(self, now, talking):
        """Called while it records: True once the speaker has been quiet for long enough."""
        if talking:
            self.heard = now
        return bool(self.silence and self.heard is not None and now - self.heard >= self.silence)


def form(body, mark):
    """The fields of a multipart form, as bytes."""
    out = {}
    for part in (b"\r\n" + body).split(b"\r\n--" + mark.encode())[1:]:
        if part.startswith(b"--"):
            break
        head, _, data = part.partition(b"\r\n\r\n")
        said = {k: quoted or plain for k, quoted, plain in re.findall(rb';\s*([\w*]+)=(?:"([^"]*)"|([^;\r\n]*))', head)}
        if b"name" in said:
            out[said[b"name"].decode("utf-8", "replace")] = data
    return out


def number(data, name, default, low, high):
    v = data.get(name, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not low <= v <= high:
        raise Refused(400, f"{name} must be a number from {low} to {high}")
    return v


class Handler(BaseHTTPRequestHandler):
    server_version, sys_version, timeout = "Milagrafo", "", 60

    def do_GET(self):
        self.answer({"/health": self.health, "/v1/models": self.models})

    def do_POST(self):
        self.answer({"/v1/audio/transcriptions": self.transcriptions, "/v1/listen": self.listen})

    def do_OPTIONS(self):       # a browser asking whether a page may call: never
        self.answer({})

    def answer(self, routes):
        try:
            self.only_programs()
            route = routes.get(self.path.split("?")[0])
            if not route:
                raise Refused(404, "Use POST /v1/audio/transcriptions, POST /v1/listen or GET /health")
            self.send(200, route())
        except (Refused, exact.Failed) as e:
            self.send(e.status, {"error": {"message": str(e)}})
        except OSError:
            pass        # the other program went away
        except Exception:
            log.exception("local address")
            self.send(500, {"error": {"message": "Something went wrong, see milagrafo.log"}})

    def only_programs(self):
        port = self.server.server_address[1]
        if self.headers.get_all("Host", []) not in ([f"127.0.0.1:{port}"], [f"localhost:{port}"]):
            raise Refused(403, "Only for programs on this PC")
        if "Origin" in self.headers or "Sec-Fetch-Site" in self.headers:
            raise Refused(403, "Web pages may not use Milagrafo")

    def send(self, status, data):
        text = isinstance(data, str)
        raw = data.encode() if text else json.dumps(data, ensure_ascii=False).encode()
        try:
            self.send_response(status)
            self.send_header("Content-Type", "text/plain; charset=utf-8" if text else "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
        except OSError:
            pass

    def log_message(self, *_):
        pass

    def log_request(self, code="-", size="-"):
        # Only known addresses by name: anything else could hold words.
        path = self.path.split("?")[0] if code == 200 else "request"
        log.info("local address: %s %s", path, int(code))

    def body(self):
        try:
            size = int(self.headers["Content-Length"] or 0)
        except ValueError:
            size = -1
        if "Transfer-Encoding" in self.headers or size < 0:
            raise Refused(411, "Content-Length is missing")
        if size > MAX_BODY:
            raise Refused(413, "Over 500 MB. Use Transcribe a recording in Milagrafo's menu")
        raw = self.rfile.read(size)
        if len(raw) < size:
            raise ConnectionError
        return raw

    # --- what it can do

    def health(self):
        return {"status": "ok" if self.server.app.engine else "loading"}

    def models(self):
        return {"object": "list", "data": [{"id": m, "object": "model"} for m in (QUICK, EXACT)]}

    def options(self, data):
        model, fmt = data.get("model") or QUICK, data.get("response_format") or "json"
        if model not in (QUICK, EXACT):
            raise Refused(400, f"model must be {QUICK} (on this PC) or {EXACT} (exact, on your transcription server)")
        if fmt not in ("json", "text", "verbose_json"):
            raise Refused(400, "response_format must be json, text or verbose_json")
        if fmt == "verbose_json" and model == QUICK:
            raise Refused(400, f"Only {EXACT} gives word times")
        if model == QUICK and not self.server.app.engine:
            raise Refused(503, "The speech model is not loaded")
        language = data.get("language") or None
        if language and not (isinstance(language, str) and re.fullmatch(r"[A-Za-z-]{2,10}", language)):
            raise Refused(400, "language must be a code such as en")
        return model, fmt, language and language.split("-")[0].lower()

    def write(self, pcm, model, fmt, language):
        app = self.server.app
        if model == EXACT:
            said = exact.transcribe(pcm, app.cfg, language)
        else:
            a = pcm / np.float32(32768)
            with self.server.one:       # one at a time, so dictation keeps some of the processor
                said = {"text": "" if is_silent(a) else app.engine.transcribe(a, language or app.cfg["language"])}
        said["text"] = app.fix(said["text"])
        return said["text"] + "\n" if fmt == "text" else said if fmt == "verbose_json" else {"text": said["text"]}

    def transcriptions(self):
        mark = self.headers.get_boundary()
        raw = self.body()
        if self.headers.get_content_type() != "multipart/form-data" or not mark:
            raise Refused(400, "Send a multipart form with the sound in file")
        data = form(raw, mark)
        sound = data.pop("file", None)
        del raw
        if not sound:
            raise Refused(400, "file is missing")
        how = self.options({k: v.decode("utf-8", "replace") for k, v in data.items()})
        with tempfile.TemporaryDirectory(prefix="milagrafo-") as d:
            at = Path(d) / "sound"
            at.write_bytes(sound)
            del sound, data
            pcm = exact.decode(at)
        return self.write(pcm, *how)

    def listen(self):
        try:
            data = json.loads(self.body() or b"{}")
        except ValueError:
            data = None
        if not isinstance(data, dict):
            raise Refused(400, "Send the options as JSON, or nothing")
        how = self.options(data)
        ask = Ask(number(data, "seconds", 60, 1, MAX_SECONDS), number(data, "silence", 2, 0, 60))
        self.server.app.asked.emit(ask)
        while not ask.over.wait(0.25):
            if self.gone():
                self.server.app.dropped.emit(ask)       # nobody is waiting for the words: close the microphone
                raise ConnectionError
        if ask.problem:
            raise ask.problem
        return self.write((np.clip(ask.sound, -1, 1) * 32767).astype(np.int16), *how)

    def gone(self):
        if not select.select([self.connection], [], [], 0)[0]:
            return False
        try:
            return not self.connection.recv(1, socket.MSG_PEEK)
        except OSError:
            return True


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"     # on Windows "reuse" would let another program take over the address

    def __init__(self, port, app):
        self.app, self.one = app, threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        TCPServer.server_bind(self)     # HTTPServer's own also looks up this PC's name, which can take seconds

    def handle_error(self, request, client_address):
        pass        # a connection that broke off; pythonw has no console to print to

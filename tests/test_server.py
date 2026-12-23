import http.client
import io
import json
import socket
import threading
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from milagrafo import config, exact
from milagrafo.server import Ask, Server, form

VOICE = (0.1 * np.sin(np.arange(16000) / 8)).astype(np.float32)


class Signal:
    def __init__(self, then):
        self.emit = then


@pytest.fixture
def app():
    a = SimpleNamespace(cfg=dict(config.DEFAULTS), asks=[], dropped_asks=[], fix=lambda t: t.replace("R 410A", "R-410A"),
                        engine=SimpleNamespace(transcribe=lambda sound, language: f"R 410A {language} {len(sound)}"))
    a.asked, a.dropped = Signal(lambda ask: (a.asks.append(ask), ask.give(VOICE))), Signal(a.dropped_asks.append)
    s = Server(0, a)
    a.port = s.server_address[1]
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield a
    s.shutdown()
    s.server_close()


def call(app, method, path, body=None, **headers):
    c = http.client.HTTPConnection("127.0.0.1", app.port, timeout=10)
    c.request(method, path, body, {k.replace("_", "-"): v for k, v in headers.items()})
    r = c.getresponse()
    raw = r.read()
    return r.status, json.loads(raw) if r.getheader("Content-Type") == "application/json" else raw.decode()


def upload(app, sound=None, **fields):
    if sound is None:
        f = io.BytesIO()
        with wave.open(f, "wb") as w:
            w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
            w.writeframes((VOICE * 32767).astype(np.int16).tobytes())
        sound = f.getvalue()
    body = b"".join(b'--X\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n' % (k.encode(), v.encode()) for k, v in fields.items())
    body += b'--X\r\nContent-Disposition: form-data; filename="name.wav"; name="file"\r\n\r\n' + sound + b"\r\n--X--\r\n"
    return call(app, "POST", "/v1/audio/transcriptions", body, Content_Type="multipart/form-data; boundary=X")


def test_only_this_pc(app):
    assert call(app, "GET", "/health") == (200, {"status": "ok"})
    with pytest.raises(OSError):
        socket.create_connection((socket.gethostbyname(socket.gethostname()), app.port), timeout=2)


@pytest.mark.parametrize("marks", [{"Origin": "https://a.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:8790"},
                                   {"Sec_Fetch_Site": "cross-site"}, {"Sec_Fetch_Site": "none"}, {"Host": "a.example"}, {"Host": ""}])
def test_web_pages_are_refused(app, marks):
    for method, path in (("GET", "/health"), ("POST", "/v1/listen"), ("POST", "/v1/audio/transcriptions"), ("OPTIONS", "/v1/listen")):
        assert call(app, method, path, **marks)[0] == 403
    assert not app.asks


def test_sound_in_text_out(app):
    assert upload(app) == (200, {"text": "R-410A en 16000"})
    assert upload(app, response_format="text", language="de-DE") == (200, "R-410A de 16000\n")


@pytest.mark.parametrize("fields", [{"model": "whisper-1"}, {"response_format": "srt"}, {"response_format": "verbose_json"}, {"language": "e n"}])
def test_wrong_options_say_so(app, fields):
    status, answer = upload(app, **fields)
    assert status == 400 and answer["error"]["message"]


def test_not_a_recording(app):
    assert upload(app, b"hello")[0] == 400 and upload(app, b"")[0] == 400
    # A playlist must not make ffmpeg open addresses.
    assert upload(app, b"#EXTM3U\n#EXTINF:5,\nhttp://127.0.0.1:%d/health\n" % app.port)[0] == 400


def test_exact_goes_to_the_gateway(app, monkeypatch):
    monkeypatch.setattr(exact, "transcribe", lambda pcm, cfg, language: {"text": "um R 410A", "words": [1]})
    assert upload(app, model="cohere-nano")[1] == {"text": "um R-410A"}
    assert upload(app, model="cohere-nano", response_format="verbose_json")[1] == {"text": "um R-410A", "words": [1]}


def test_listen(app):
    assert call(app, "POST", "/v1/listen") == (200, {"text": "R-410A en 16000"})
    assert call(app, "POST", "/v1/listen", '{"seconds": 5, "silence": 0}')[0] == 200
    assert [(a.seconds, a.silence) for a in app.asks] == [(60, 2), (5, 0)]
    for wrong in ("[]", "{", '{"seconds": 0}', '{"seconds": true}', '{"silence": "2"}', '{"seconds": NaN}'):
        assert call(app, "POST", "/v1/listen", wrong)[0] == 400
    app.asked.emit = lambda ask: ask.fail(409, "busy")
    assert call(app, "POST", "/v1/listen")[0] == 409


def test_microphone_is_let_go_when_the_program_leaves(app):
    asked, left = threading.Event(), threading.Event()
    app.asked.emit, app.dropped.emit = lambda ask: asked.set(), lambda ask: left.set()
    s = socket.create_connection(("127.0.0.1", app.port))
    s.sendall(b"POST /v1/listen HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % app.port)
    assert asked.wait(5) and not left.wait(0.6)
    s.close()
    assert left.wait(5)


def test_listening_ends_after_the_speaker_is_quiet():
    a = Ask(60, 2)
    assert not a.ended(0, False) and not a.ended(50, False)         # waits for the first word
    assert not a.ended(51, True) and not a.ended(52.9, False) and a.ended(53, False)
    assert not Ask(60, 0).ended(1, True)


def test_form_keeps_every_byte():
    sound = bytes(range(256)) + b"\r\n--Xy\r\n\r\n\n\r"
    body = b'--XyZ\r\nContent-Disposition: form-data; filename="name=a"; name="file"\r\n\r\n' + sound + b"\r\n--XyZ--\r\n"
    assert form(body, "XyZ") == {"file": sound}


# --- exact transcripts

def timed(*words):
    return {"text": " ".join(w for w, _, _ in words), "words": [{"word": w, "start": s, "end": e} for w, s, e in words]}


def test_paragraphs():
    said = timed(("Hello", 0, 1), ("there.", 1, 2), ("um", 3700, 3701), ("R", 3701, 3702), ("410A", 3702, 3703))
    assert exact.paragraphs(said) == "[0:00:00] Hello there.\n\n[1:01:40] um R 410A"
    assert exact.paragraphs(said, lambda t: t.replace("R 410A", "R-410A")).endswith("um R-410A")
    talk = timed(*[(f"w{i}." if i % 10 == 9 else f"w{i}", i, i + 1) for i in range(100)])
    assert [p[:9] for p in exact.paragraphs(talk).split("\n\n")] == ["[0:00:00]", "[0:00:50]"]


def test_no_word_is_lost_when_the_times_do_not_fit():
    said = timed(("one", 0, 1), ("two", 1, 2))
    said["text"] = "one two three"
    assert exact.paragraphs(said) == "one two three"
    assert exact.paragraphs({"text": ""}) == ""


def test_a_transcript_never_replaces_a_file(tmp_path):
    (tmp_path / "a.txt").write_text("mine")
    assert exact.save(tmp_path / "a.m4a", "new").name == "a (2).txt"
    assert (tmp_path / "a.txt").read_text() == "mine"


@pytest.fixture
def gateway(tmp_path):
    """Stands in for the transcription server."""
    from http.server import BaseHTTPRequestHandler, HTTPServer
    seen = SimpleNamespace(status=200, answer={"text": "um yes", "words": []})

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            seen.key, seen.path = self.headers["Authorization"], self.path
            seen.form = form(self.rfile.read(int(self.headers["Content-Length"])), self.headers.get_boundary())
            self.send_response(seen.status)
            self.end_headers()
            self.wfile.write(json.dumps(seen.answer).encode())

        def log_message(self, *_):
            pass

    s = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    (tmp_path / "key").write_text("not-a-real-key\r\n")
    seen.cfg = {**config.DEFAULTS, "gateway": f"http://127.0.0.1:{s.server_address[1]}", "gateway_key_file": str(tmp_path / "key")}
    yield seen
    s.shutdown()
    s.server_close()


def test_gateway_request(gateway):
    pcm = np.arange(1600, dtype=np.int16)
    assert exact.transcribe(pcm, gateway.cfg)["text"] == "um yes"
    assert gateway.path == "/v1/audio/transcriptions" and gateway.key == "Bearer not-a-real-key"
    assert gateway.form["model"] == b"cohere-nano" and gateway.form["language"] == b"en"
    with wave.open(io.BytesIO(gateway.form["file"])) as w:
        assert w.getframerate() == 16000 and w.readframes(9999) == pcm.tobytes()


def test_gateway_problems_are_explained_without_the_key(gateway, tmp_path):
    pcm = np.zeros(1600, np.int16)
    for status, ours in ((401, 502), (400, 400), (503, 502)):
        gateway.status, gateway.answer = status, {"detail": "why"}
        with pytest.raises(exact.Failed) as e:
            exact.transcribe(pcm, gateway.cfg)
        assert e.value.status == ours and "not-a-real-key" not in str(e.value)
    with pytest.raises(exact.Failed, match="does not answer"):
        exact.transcribe(pcm, {**gateway.cfg, "gateway": "http://127.0.0.1:1"})
    with pytest.raises(exact.Failed, match="key file"):
        exact.transcribe(pcm, {**gateway.cfg, "gateway_key_file": str(tmp_path / "none")})

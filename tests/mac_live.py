"""Tries the finished Milagrafo.app on a throwaway Mac of GitHub's: a voice from a file, real key presses, a real text window.

Never run this on a Mac that somebody uses: it gives Milagrafo permissions behind the owner's back, which only works
where Apple's protection is switched off, and it takes over the sound and the keyboard."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import Quartz as q

if os.environ.get("GITHUB_ACTIONS") != "true":
    sys.exit("Only for GitHub's machines, see above")

APP, HOME = "/Applications/Milagrafo.app", Path.home() / "Library/Application Support/Milagrafo"
SHOTS, NOTE, CLIP = Path("shots"), Path.home() / "note.txt", Path("clip.aiff")
SAID = "The quick brown fox jumps over the lazy dog."
PORT = 8790
SHOTS.mkdir(exist_ok=True)
failed = []


def sh(*cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, timeout=60, **kw)
    if r.returncode:
        print("  !", " ".join(map(str, cmd))[:150], "->", (r.stderr or r.stdout).strip()[:300])
    return r.stdout.strip()


def shot(name):
    sh("screencapture", "-x", SHOTS / f"{name}.png")


def check(name, ok, more=""):
    print("PASS" if ok else "FAIL", name, more, flush=True)
    if not ok:
        failed.append(name)


def until(what, seconds, every=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if got := what():
            return got
        time.sleep(every)


def key(code, down, flags=0, modifier=False):
    e = q.CGEventCreateKeyboardEvent(None, code, down)
    if modifier:
        q.CGEventSetType(e, q.kCGEventFlagsChanged)
    q.CGEventSetFlags(e, flags)
    q.CGEventPost(q.kCGHIDEventTap, e)


def talk_key(down):
    key(61, down, 0x40 | q.kCGEventFlagMaskAlternate if down else 0, modifier=True)


def tap(code, flags=0):
    key(code, True, flags), time.sleep(0.03), key(code, False, flags)


def click(x, y):
    for kind in (q.kCGEventMouseMoved, q.kCGEventLeftMouseDown, q.kCGEventLeftMouseUp):
        q.CGEventPost(q.kCGHIDEventTap, q.CGEventCreateMouseEvent(None, kind, (x, y), q.kCGMouseButtonLeft))
        time.sleep(0.08)


def say():
    sh("afplay", CLIP)
    time.sleep(0.3)


def note():
    """What TextEdit holds now: save it, then read the file."""
    tap(1, q.kCGEventFlagMaskCommand)
    time.sleep(0.5)
    return NOTE.read_text(encoding="utf-8")


def heard(text):
    return sum(w in text.lower() for w in ("quick", "brown", "fox", "jump", "lazy", "dog")) >= 5


def typed(before, seconds=15):
    """The words that came in since, once they have."""
    return until(lambda: (now := note()) != before and now[len(before):], seconds, 0.7) or ""


def dictations():
    """How many recordings Milagrafo has written out, whether or not the words arrived anywhere."""
    return (HOME / "milagrafo.log").read_text().count("s of speech in")


def health():
    try:
        return json.load(urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2))["status"] == "ok"
    except OSError:
        return False


def permit():
    system = "/Library/Application Support/com.apple.TCC/TCC.db"
    user = str(Path.home() / "Library/Application Support/com.apple.TCC/TCC.db")
    if int(sh("sw_vers", "-productVersion").split(".")[0]) >= 27:
        user = sh("sudo", "find", "/private/var/containers/Data/ProtectedSystem", "-path", "*/com.apple.TCC/TCC.db").splitlines()
    for db in [system, *([user] if isinstance(user, str) else user)]:
        for what in ("kTCCServiceAccessibility", "kTCCServiceMicrophone"):
            sh("sudo", "sqlite3", db, "INSERT OR REPLACE INTO access(service,client,client_type,auth_value,auth_reason,auth_version,"
               f"indirect_object_identifier) VALUES('{what}','com.milagrafo.app',0,2,4,1,'UNUSED');")
    sh("sudo", "killall", "tccd")
    time.sleep(1)


def pill():
    """Where the pill's window is: x, y, width, height."""
    for w in q.CGWindowListCopyWindowInfo(q.kCGWindowListOptionOnScreenOnly, q.kCGNullWindowID):
        b = w["kCGWindowBounds"]
        if w["kCGWindowOwnerName"] == "Milagrafo" and b["Y"] > 100:
            return b["X"], b["Y"], b["Width"], b["Height"], w["kCGWindowLayer"]


def main():
    print(sh("sw_vers"), sh("csrutil", "status"), sep="\n")
    sh("say", "-o", CLIP, SAID)
    for way in ("input", "output"):
        sh("SwitchAudioSource", "-t", way, "-s", "BlackHole 2ch")
    sh("osascript", "-e", "set volume output volume 100 input volume 100")

    # A first start, as a friend sees it: nothing allowed yet.
    sh("open", APP)
    until(lambda: (HOME / "config.json").exists(), 40)
    time.sleep(3)
    shot("1-first-start")
    check("first start waits for permission", bool(sh("pgrep", "-x", "Milagrafo")) and (HOME / "config.json").exists())
    sh("pkill", "-x", "Milagrafo")
    until(lambda: not subprocess.run(["pgrep", "-x", "Milagrafo"], capture_output=True).stdout, 10)
    for asker in ("UserNotificationCenter", "universalAccessAuthWarn"):
        subprocess.run(["pkill", "-x", asker], capture_output=True)

    permit()
    cfg = json.loads((HOME / "config.json").read_text())
    (HOME / "config.json").write_text(json.dumps(cfg | {"port": PORT}))
    sh("open", APP)
    check("model loads", bool(until(health, 40)))
    out = sh("curl", "-s", "-F", f"file=@{CLIP}", f"http://127.0.0.1:{PORT}/v1/audio/transcriptions")
    check("recording to text", heard(out), out)

    NOTE.write_text("")
    sh("open", "-a", "TextEdit", NOTE)
    time.sleep(4)
    shot("2-ready")
    where = pill()
    check("pill is on screen, above other windows", bool(where) and where[4] > 0, where)
    tap(7), time.sleep(0.3)
    check("the test itself can type and read", note() == "x", repr(note()))      # else the rest would say nothing
    tap(51)
    check("pill's window is no bigger than the pill", where and where[2] < 60, where)
    subprocess.run(["pbcopy"], input=b"keep me", check=True)

    now = note()
    talk_key(True), time.sleep(0.5), say(), shot("3-listening"), talk_key(False)
    text = typed(now)
    shot("4-typed")
    check("hold and talk types at the cursor", heard(text), repr(text))
    time.sleep(0.6)
    check("old clipboard is back", sh("pbpaste") == "keep me", repr(sh("pbpaste")))

    now = note()
    for down in (True, False, True, False):
        talk_key(down), time.sleep(0.08)
    time.sleep(0.4), say(), shot("5-hands-free")
    talk_key(True), time.sleep(0.05), talk_key(False)
    text = typed(now)
    check("two taps, hands-free", heard(text), repr(text))

    now = note()
    count = dictations()
    talk_key(True), time.sleep(0.4), say(), tap(53), talk_key(False)
    check("Esc throws it away", not typed(now, 5) and dictations() == count, dictations())

    if where:
        x, y, w, h, _ = where
        now = note()
        click(x + w / 2, y + h / 2), time.sleep(0.5), say(), shot("6-clicked"), click(x + w / 2, y + h / 2)
        text = typed(now)
        check("a click on the pill, focus stays in the text", heard(text), repr(text))
        now, count = note(), dictations()
        click(x - 12, y + h / 2), time.sleep(0.5), say(), click(x - 12, y + h / 2)
        check("clicks beside the pill go through", not typed(now, 5) and dictations() == count, dictations())
        shot("7-beside")
    shot("8-end")
    print((HOME / "milagrafo.log").read_text())
    sys.exit(f"Failed: {', '.join(failed)}" if failed else 0)


main()

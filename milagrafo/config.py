"""Settings and word fixes, two small JSON files in %APPDATA%/Milagrafo. Both can be edited by hand."""
import json
import os
import re
import sys
from pathlib import Path

INSTALLED = getattr(sys, "frozen", False)      # the packaged Milagrafo.exe, not the source
ROOT = Path(sys.executable).parent if INSTALLED else Path(__file__).resolve().parent.parent
HOME = Path(os.environ["APPDATA"]) / "Milagrafo"
CONFIG, WORDS = HOME / "config.json", HOME / "words.json"

DEFAULTS = {
    "key": "right alt",        # see hotkey.KEYS
    "mic": "",                  # empty: the Windows default microphone
    "language": "en",
    "pill_place": "clock",      # "clock" (above the clock) or "center" (bottom middle)
    "show_idle_pill": True,
    "trailing_space": True,     # so the next dictation does not stick to this one
    "port": 0,                  # the local address for other programs, such as 8790; 0 is off
    "gateway": "",              # a server with cohere-nano, for exact transcripts; empty: not in the menu
    "gateway_key_file": "",     # where the key is, never the key itself
}
FIRST_WORDS = {
    "_how": "What the program hears on the left, what it should write on the right. Saved changes apply to the next dictation.",
    "chat gpt": "ChatGPT",
}


def _write(path, data):
    HOME.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def load():
    try:
        saved = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    return {k: saved.get(k, v) for k, v in DEFAULTS.items()}


def save(cfg):
    _write(CONFIG, cfg)


def words():
    """The word fixes; raises ValueError if the file was edited into something unreadable."""
    if not WORDS.exists():
        _write(WORDS, FIRST_WORDS)
    data = json.loads(WORDS.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("words.json must be a list of \"heard\": \"write\" pairs in { }")
    return {k: v for k, v in data.items() if k and not k.startswith("_") and isinstance(v, str)}


def fix_words(text, fixes):
    if not fixes:
        return text
    table = {k.lower(): v for k, v in fixes.items()}
    longest_first = sorted(table, key=len, reverse=True)
    pattern = r"(?<!\w)(" + "|".join(re.escape(k) for k in longest_first) + r")(?!\w)"
    return re.sub(pattern, lambda m: table[m[0].lower()], text, flags=re.IGNORECASE)

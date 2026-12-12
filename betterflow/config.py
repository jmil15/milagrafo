"""Settings and word fixes, two small JSON files in %APPDATA%/BetterFlow. Both can be edited by hand."""
import json
import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOME = Path(os.environ["APPDATA"]) / "BetterFlow"
CONFIG, WORDS = HOME / "config.json", HOME / "words.json"

DEFAULTS = {
    "key": "right alt",        # see hotkey.KEYS
    "mic": "",                  # empty: the Windows default microphone
    "language": "en",
    "pill_place": "clock",      # "clock" (above the clock) or "center" (bottom middle)
    "show_idle_pill": True,
    "trailing_space": True,     # so the next dictation does not stick to this one
}
FIRST_WORDS = {
    "_how": "What the program hears on the left, what it should write on the right. Saved changes apply to the next dictation.",
    "R 410A": "R-410A",
    "R410A": "R-410A",
    "R 454B": "R-454B",
    "R454B": "R-454B",
    "G B 10": "GB10",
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

# BetterFlow

Hold a key, talk, let go, and the words appear at the cursor. Runs on this PC: no account, no cloud, and
it works with the GB10 off.

| Do this | What happens |
|---|---|
| Hold **Right Alt** and talk, then let go | The words are typed where the cursor is |
| Tap Right Alt twice, or click the pill | Keeps listening until you tap or click again (orange outline) |
| Esc | Throws the recording away |
| Right-click the pill, or click the icon by the clock | Menu: microphone, talk key, pill position, my words, start with Windows |

The pill above the clock: waves while you speak, flat dots when it hears nothing, a travelling wave while
it writes, a tick when done.

**My words** (`%APPDATA%/BetterFlow/words.json`) corrects what the model gets wrong: what it hears on the
left, what to write on the right.

## Good to know

- The microphone is open only while recording. Sound is never saved, and what you said is never logged.
- It cannot type into a program running as administrator; Windows blocks that.
- The talk key can be changed in the menu. While it is Right Alt, other programs do not see that key
  (otherwise it would open their menu bar); Left Alt is untouched. Another key during the hold drops the
  recording.
- Ten minutes is the longest single recording.

## Run and change

Start: the BetterFlow entry in the Start menu, or `.venv\Scripts\pythonw.exe BetterFlow.pyw`.

| File | Job |
|---|---|
| `betterflow/app.py` | Puts it together, menu |
| `betterflow/ui.py` | Pill and tray icon |
| `betterflow/engine.py` | Speech to text (Cohere Nano, CPU) |
| `betterflow/hotkey.py`, `audio.py`, `paste.py`, `config.py` | Talk key, microphone, typing, settings |

Set up again: `python -m venv .venv`, install `requirements.txt`, put the model in `models/cohere-nano`
([NOTICE.md](NOTICE.md)). Tests: `.venv\Scripts\python -m pytest -c pytest.ini tests`.

## Not built yet

- A local address other programs can send sound to, or ask to listen.
- Exact transcripts of recordings and meetings through `cohere-nano` on the GB10.

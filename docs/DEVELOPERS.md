# Milagrafo for developers

## Run from source

Python 3.12 on Windows:

    python -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\pythonw Milagrafo.pyw

First put the speech model in `models/cohere-nano`; [NOTICE.md](../NOTICE.md) says which one. Tests:
`.venv\Scripts\python -m pytest -c pytest.ini tests` (they need `ffmpeg` on the PATH).

| File | Job |
|---|---|
| `milagrafo/app.py` | Puts it together, menu |
| `milagrafo/ui.py` | Pill and tray icon |
| `milagrafo/engine.py` | Speech to text (Cohere Transcribe Nano, on the processor) |
| `milagrafo/hotkey.py`, `audio.py`, `paste.py`, `config.py` | Talk key, microphone, typing, settings |
| `milagrafo/server.py` | The local address for other programs |
| `milagrafo/exact.py` | Exact transcripts through a server of your own |
| `packaging/` | The installer |
| `site/` | milagrafo.com |

## Make the installer

`python packaging/build.py` writes `dist/Milagrafo-Setup.exe`. It needs the model and
[Inno Setup 6](https://jrsoftware.org/isinfo.php).

## Use it from other programs

Off by default. Put `"port": 8790` in `config.json` and restart. Programs on the same PC can then send a recording,
or ask Milagrafo to listen:

    curl -F file=@note.m4a http://127.0.0.1:8790/v1/audio/transcriptions
    curl -X POST http://127.0.0.1:8790/v1/listen

Each answers `{"text": "..."}`, or `{"error": {"message": "..."}}` with the reason. Reading recordings needs `ffmpeg`
on the PATH.

| Option | For | Meaning |
|---|---|---|
| `model` | both | `dictation` (default, on this PC) or `cohere-nano` (exact, on your own server, see below) |
| `language` | both | a code such as `en`; default from the settings |
| `response_format` | both | `json`, `text`, or `verbose_json` (word times, only with `cohere-nano`) |
| `seconds` | listen | the longest it listens, default 60, at most 600 |
| `silence` | listen | stop after this many quiet seconds once somebody has spoken, default 2; 0 for never |

The first address takes a form like OpenAI's, up to 500 MB. `/v1/listen` takes its options as JSON and shows on the
pill. Web pages are refused. **There is no password:** any program running on the PC can use it while it is on.

## Exact transcripts

If you run a transcription server with an OpenAI-style `/v1/audio/transcriptions` address and a model called
`cohere-nano`, set `gateway` (its `http://` address) and `gateway_key_file` (a file holding its key) in
`config.json`. The menu then shows **Transcribe a recording**, which saves a word-for-word transcript with times next
to the recording. That sound does go to the server you set.

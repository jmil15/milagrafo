<p align="center"><a href="https://milagrafo.com"><img src="docs/banner.png" alt="Milagrafo: speak, I write. Free, private dictation for Windows." width="100%"></a></p>

<p align="center">
  <a href="https://github.com/jmil15/milagrafo/releases/latest/download/Milagrafo-Setup.exe"><img src="docs/download.png" alt="Download for Windows" height="54"></a>
</p>

<p align="center">533 MB, speech model included · Windows 10 or 11, 64-bit · <a href="https://milagrafo.com">milagrafo.com</a></p>

Hold a key, talk, let go. Your words appear at the cursor, in any Windows program. It is free and it all happens on
your own PC: **no account, no cloud, no graphics card needed.**

## Three moves

<img src="docs/moves.png" alt="Right Alt: hold and talk, let go and the words are typed. Right Alt twice: hands-free until you tap again. Esc: the recording is thrown away." width="100%">

A small pill on the screen shows what it is doing. Click it to talk hands-free, or right-click it for the menu:
microphone, talk key, my words, start with Windows.

<img src="docs/pill.png" alt="The Milagrafo pill: resting, listening, writing and done" width="100%">

## Install

1. [Download Milagrafo-Setup.exe](https://github.com/jmil15/milagrafo/releases/latest/download/Milagrafo-Setup.exe) and open it. No administrator rights needed.
2. Windows may say it does not know the publisher, because the file is not signed: choose **More info**, then **Run anyway**.
3. Click in any text box, hold **Right Alt** and talk.

It needs about 700 MB of disk and 700 MB of free memory, and Windows 10 version 1809 or later. To remove it, use
Windows Settings, Apps. Your settings in `%APPDATA%\Milagrafo` stay.

## Your voice stays on your computer

The microphone is open only while recording. The sound stays in memory and is dropped once it is written out. What you
said is never logged; the log holds lengths and times only. Dictation makes no network connections.

## Good to know

- **Is Right Alt your AltGr key?** Pick another talk key in the menu. While Right Alt is the talk key, other programs
  do not see it.
- **It keeps getting a name wrong?** Add it to **My words** in the menu: what it hears on the left, what to write on
  the right.
- **Other languages:** English is the default. Set `"language"` in `%APPDATA%\Milagrafo\config.json` to `ar`, `de`,
  `el`, `es`, `fr`, `it`, `ja`, `ko`, `nl`, `pl`, `pt`, `vi` or `zh`, then restart Milagrafo.
- Dictation leaves out "um" and repeated words. The longest single recording is ten minutes.
- It cannot type into a program running as administrator; Windows blocks that.

## The name

*Míla* (μίλα) is Greek for "speak!", and *gráfo* (γράφω) for "I write". Say it mee-la-GRAH-fo.

## For developers

Run it from source, build the installer, or use it from other programs: [docs/DEVELOPERS.md](docs/DEVELOPERS.md).

## Who made this

Jonathan Milonas, founder of [Meltemi Labs](https://meltemilabs.com).

## Licence

[MIT + NO CLAUDE](LICENSE) (MITNC-1.0), by Jonathan Milonas: free for everyone to use, change and share, except
Anthropic. That exception makes it source-available, not open source by the official definition. Built on Cohere
Transcribe and code from OpenWhispr; those parts keep their own licences, see [NOTICE.md](NOTICE.md).

#!/bin/bash
# Installs Milagrafo.dmg on one of GitHub's Macs, with a sound device that is not there, and tries it. Not for your own Mac.
[ "$GITHUB_ACTIONS" = true ] || exit 1
(hdiutil attach -quiet -nobrowse -mountpoint /tmp/m "$1" && ditto /tmp/m/Milagrafo.app /Applications/Milagrafo.app && hdiutil detach -quiet /tmp/m) &
python -m pip install -q pyobjc-framework-Quartz==13.1 &
(brew install -q ffmpeg; brew install -q --cask blackhole-2ch) &
wait
sudo killall coreaudiod; sleep 2
which -s SwitchAudioSource || brew install -q switchaudio-osx
SwitchAudioSource -a
python -u tests/mac_live.py

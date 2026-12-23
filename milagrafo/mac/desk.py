"""The Mac desktop: permissions, start at login, open files, run only once."""
import ctypes
import fcntl
import os
import plistlib
import subprocess
import sys
from pathlib import Path

import AppKit
import AVFoundation
import objc

from .. import config

AGENT = Path.home() / "Library" / "LaunchAgents" / "com.milagrafo.app.plist"
FONT = (".AppleSystemUIFont", 12)
MIC_DEFAULT, AUTOSTART, PASTE_KEYS = "Mac default", "Start at login", "Cmd+V"
PLACES = [("Bottom right", "clock"), ("Bottom middle", "center")]
TIGHT_PILL = True
MENU_BY_HAND = False    # the menu bar opens the menu itself


def command():
    return [sys.executable] if config.INSTALLED else [sys.executable, str(config.ROOT / "Milagrafo.pyw")]


def autostarts():
    try:
        return plistlib.loads(AGENT.read_bytes())["ProgramArguments"] == command()
    except (OSError, ValueError, KeyError, plistlib.InvalidFileException):
        return False


def autostart(on):
    if on:
        AGENT.parent.mkdir(parents=True, exist_ok=True)
        AGENT.write_bytes(plistlib.dumps({"Label": "com.milagrafo.app", "ProgramArguments": command(), "RunAtLoad": True,
                                          "ProcessType": "Interactive"}))
    else:
        AGENT.unlink(missing_ok=True)


def edit(path):
    subprocess.Popen(["/usr/bin/open", "-t", str(path)])


def show(path):
    subprocess.Popen(["/usr/bin/open", str(path)])


def alone():
    """Something to hold on to until the end, or None if Milagrafo already runs."""
    lock = open(config.HOME / "running", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return lock


def prepare():
    """No icon in the Dock, and the question about the microphone now rather than in the middle of a sentence."""
    AppKit.NSApplication.sharedApplication().setActivationPolicy_(AppKit.NSApplicationActivationPolicyAccessory)
    microphone_problem()


def float_window(widget):
    """The pill stays above other programs, on every desktop and beside full-screen ones, and never takes the focus."""
    if os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        return
    w = objc.objc_object(c_void_p=ctypes.c_void_p(int(widget.winId()))).window()
    w.setStyleMask_(w.styleMask() | AppKit.NSWindowStyleMaskNonactivatingPanel)
    w.setHidesOnDeactivate_(False)
    w.setLevel_(AppKit.NSStatusWindowLevel)
    w.setCollectionBehavior_(AppKit.NSWindowCollectionBehaviorCanJoinAllSpaces | AppKit.NSWindowCollectionBehaviorStationary
                             | AppKit.NSWindowCollectionBehaviorFullScreenAuxiliary | AppKit.NSWindowCollectionBehaviorIgnoresCycle)


def microphone_asked():
    """Whether the person has answered the question about the microphone."""
    return AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(AVFoundation.AVMediaTypeAudio) != AVFoundation.AVAuthorizationStatusNotDetermined


def microphone_problem():
    """Without permission a Mac does not refuse: it records silence. So ask first."""
    sound = AVFoundation.AVMediaTypeAudio
    allowed = AVFoundation.AVCaptureDevice.authorizationStatusForMediaType_(sound)
    if allowed == AVFoundation.AVAuthorizationStatusNotDetermined:
        AVFoundation.AVCaptureDevice.requestAccessForMediaType_completionHandler_(sound, lambda ok: None)
        return "Allow the microphone, then try again"
    return "" if allowed == AVFoundation.AVAuthorizationStatusAuthorized else "Allow the microphone in Settings"

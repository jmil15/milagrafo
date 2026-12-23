"""The Windows desktop: start with Windows, open files, run only once."""
import os
import sys
import winreg

import win32api
import win32event
import winerror

from .. import config

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
FONT = ("Segoe UI", 9)
MIC_DEFAULT, AUTOSTART, PASTE_KEYS = "Windows default", "Start with Windows", "Ctrl+V"
PLACES = [("Above the clock", "clock"), ("Bottom middle", "center")]
TIGHT_PILL = False
MENU_BY_HAND = True     # a left click on the tray icon opens nothing by itself


def command():
    if config.INSTALLED:
        return f'"{sys.executable}"'
    return f'"{config.ROOT / ".venv" / "Scripts" / "pythonw.exe"}" "{config.ROOT / "Milagrafo.pyw"}"'


def autostarts():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN) as k:
            return winreg.QueryValueEx(k, "Milagrafo")[0] == command()
    except OSError:
        return False


def autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, "Milagrafo", 0, winreg.REG_SZ, command())
        else:
            try:
                winreg.DeleteValue(k, "Milagrafo")
            except FileNotFoundError:
                pass


def edit(path):
    os.startfile(path, "edit")


def show(path):
    os.startfile(path)


def alone():
    """Something to hold on to until the end, or None if Milagrafo already runs. The installer looks for it too."""
    lock = win32event.CreateMutex(None, False, os.environ.get("MILAGRAFO_INSTANCE", "Milagrafo-single"))
    return None if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS else lock


def prepare():
    pass


def float_window(widget):
    pass


def microphone_problem():
    return ""

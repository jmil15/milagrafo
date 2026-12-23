"""Puts text at the cursor: clipboard, paste shortcut, then the old clipboard back."""
import ctypes
import ctypes.wintypes as wt
import time

import win32api
import win32clipboard as cb
import win32con
import win32gui
import win32process

user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
for fn, res, args in ((user32.GetClipboardData, wt.HANDLE, [wt.UINT]), (user32.SetClipboardData, wt.HANDLE, [wt.UINT, wt.HANDLE]),
                      (kernel32.GlobalSize, ctypes.c_size_t, [wt.HANDLE]), (kernel32.GlobalLock, ctypes.c_void_p, [wt.HANDLE]),
                      (kernel32.GlobalUnlock, wt.BOOL, [wt.HANDLE]), (kernel32.GlobalFree, wt.HANDLE, [wt.HANDLE]),
                      (kernel32.GlobalAlloc, wt.HANDLE, [wt.UINT, ctypes.c_size_t])):
    fn.restype, fn.argtypes = res, args
CTRL, SHIFT, V, INSERT = 0x11, 0x10, 0x56, 0x2D
SHORTCUT = {  # programs where Ctrl+V does not paste
    "windowsterminal.exe": (CTRL, SHIFT, V), "wezterm-gui.exe": (CTRL, SHIFT, V), "alacritty.exe": (CTRL, SHIFT, V),
    "hyper.exe": (CTRL, SHIFT, V), "tabby.exe": (CTRL, SHIFT, V), "kitty.exe": (CTRL, SHIFT, V),
    "mintty.exe": (SHIFT, INSERT), "putty.exe": (SHIFT, INSERT),
}
# Formats that are handles to pictures or windows objects, not plain memory: they cannot be copied as bytes.
HANDLES = {win32con.CF_BITMAP, win32con.CF_PALETTE, win32con.CF_METAFILEPICT, win32con.CF_ENHMETAFILE, win32con.CF_OWNERDISPLAY,
           win32con.CF_DSPBITMAP, win32con.CF_DSPMETAFILEPICT, win32con.CF_DSPENHMETAFILE}
OLE = {"DataObject", "Ole Private Data"}  # belong to the program that copied, useless after it lets go


class _Key(ctypes.Structure):
    _fields_ = [("vk", wt.WORD), ("scan", wt.WORD), ("flags", wt.DWORD), ("time", wt.DWORD), ("extra", ctypes.c_size_t)]


class _Input(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("ki", _Key), ("pad", ctypes.c_byte * 32)]
    _anonymous_, _fields_ = ("u",), [("type", wt.DWORD), ("u", _U)]


def press(keys):
    events = [(k, 0) for k in keys] + [(k, 2) for k in reversed(keys)]
    arr = (_Input * len(events))()
    for e, (vk, up) in zip(arr, events):
        e.type = 1
        e.ki = _Key(vk, user32.MapVirtualKeyW(vk, 0), up | (1 if vk == INSERT else 0), 0, 0)
    return user32.SendInput(len(events), arr, ctypes.sizeof(_Input)) == len(events)


def front_program():
    """File name of the program in front, or "" if Windows will not say."""
    try:
        pid = win32process.GetWindowThreadProcessId(win32gui.GetForegroundWindow())[1]
        h = win32api.OpenProcess(0x1000, False, pid)
        try:
            return win32process.GetModuleFileNameEx(h, 0).rsplit("\\", 1)[-1].lower()
        finally:
            win32api.CloseHandle(h)
    except Exception:
        return ""


def _open():
    for _ in range(20):
        try:
            return cb.OpenClipboard()
        except Exception:
            time.sleep(0.02)
    raise RuntimeError("Another program is holding the clipboard")


def _bytes(handle):
    size, at = kernel32.GlobalSize(handle), kernel32.GlobalLock(handle)
    if not at:
        return None
    try:
        return ctypes.string_at(at, size)
    finally:
        kernel32.GlobalUnlock(handle)


def _save():
    """Everything on the clipboard, byte for byte: text, pictures, copied files."""
    _open()
    try:
        kept, f = [], cb.EnumClipboardFormats(0)
        while f:
            if f not in HANDLES and not (f >= 0xC000 and cb.GetClipboardFormatName(f) in OLE):
                h = user32.GetClipboardData(f)
                data = _bytes(h) if h else None
                if data is not None:
                    kept.append((f, data))
            f = cb.EnumClipboardFormats(f)
        return kept
    finally:
        cb.CloseClipboard()


def _set(items):
    _open()
    try:
        cb.EmptyClipboard()
        for f, data in items:
            h = kernel32.GlobalAlloc(2, max(1, len(data)))
            ctypes.memmove(kernel32.GlobalLock(h), data, len(data))
            kernel32.GlobalUnlock(h)
            if not user32.SetClipboardData(f, h):
                kernel32.GlobalFree(h)
    finally:
        cb.CloseClipboard()


def _text(text):
    return (win32con.CF_UNICODETEXT, (text + "\0").encode("utf-16-le"))


def copy(text):
    _set([_text(text)])


def paste(text):
    before = _save()
    # These two marks keep the dictation out of the Win+V history and clipboard managers.
    marks = [(cb.RegisterClipboardFormat("ExcludeClipboardContentFromMonitorProcessing"), b"\0\0\0\0"),
             (cb.RegisterClipboardFormat("CanIncludeInClipboardHistory"), b"\0\0\0\0")]
    _set([_text(text)] + marks)
    mine = user32.GetClipboardSequenceNumber()
    for _ in range(100):  # a Ctrl, Shift, Alt or Win still held would change the shortcut
        if not any(user32.GetAsyncKeyState(k) & 0x8000 for k in (0x10, 0x11, 0x12, 0x5B, 0x5C)):
            break
        time.sleep(0.01)
    if not press(SHORTCUT.get(front_program(), (CTRL, V))):
        return False  # blocked: leave the text on the clipboard so it can be pasted by hand
    time.sleep(0.5)  # the program reads the clipboard after the key press
    if before and user32.GetClipboardSequenceNumber() == mine:  # nobody copied anything meanwhile
        _set(before)
    return True

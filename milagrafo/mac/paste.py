"""Puts text at the cursor on a Mac: clipboard, Cmd+V, then the old clipboard back."""
import time

import AppKit
import objc
import Quartz as q

from .keys import OURS, allowed

V = 9
TEXT = AppKit.NSPasteboardTypeString
# These two marks keep the dictation out of clipboard managers, see nspasteboard.org.
MARKS = ("org.nspasteboard.TransientType", "org.nspasteboard.ConcealedType")
ASK, NEVER = 1, 3


def _board():
    return AppKit.NSPasteboard.generalPasteboard()


def _readable(board):
    """False if macOS would stop the person with a question, or refuse, when a program reads the clipboard."""
    return not board.respondsToSelector_("accessBehavior") or board.accessBehavior() not in (ASK, NEVER)


def _save(board):
    """Everything on the clipboard: text, pictures, copied files."""
    return [[(t, data) for t in item.types() if (data := item.dataForType_(t)) is not None] for item in board.pasteboardItems() or []]


def _set(board, items):
    board.clearContents()
    made = []
    for item in items:
        new = AppKit.NSPasteboardItem.alloc().init()
        for kind, data in item:
            new.setData_forType_(data, kind)
        made.append(new)
    if made:
        board.writeObjects_(made)


def _text(board, text, marks=()):
    # On this Mac only: not to the iPhone's clipboard.
    board.prepareForNewContentsWithOptions_(AppKit.NSPasteboardContentsCurrentHostOnly)
    board.setString_forType_(text, TEXT)
    for m in marks:
        board.setString_forType_("", m)


def _send(down, up):
    for e in (down, up):
        q.CGEventSetIntegerValueField(e, q.kCGEventSourceUserData, OURS)
        q.CGEventPost(q.kCGSessionEventTap, e)


def _press_paste():
    events = [q.CGEventCreateKeyboardEvent(None, V, down) for down in (True, False)]
    for e in events:
        q.CGEventSetFlags(e, q.kCGEventFlagMaskCommand)     # only Cmd, whatever else is held
    _send(*events)


def _type(text):
    """Letter by letter, for when the clipboard may not be read and so could not be put back."""
    raw = text.encode("utf-16-le")
    at = 0
    while at < len(raw):
        end = min(at + 40, len(raw))        # macOS takes at most 20 units at a time
        if end < len(raw) and 0xD8 <= raw[end - 1] <= 0xDB:
            end -= 2                        # not through the middle of an emoji
        piece = raw[at:end].decode("utf-16-le")
        events = [q.CGEventCreateKeyboardEvent(None, 0, down) for down in (True, False)]
        for e in events:
            q.CGEventSetFlags(e, 0)
            q.CGEventKeyboardSetUnicodeString(e, (end - at) // 2, piece)
        _send(*events)
        time.sleep(0.008)
        at = end


def copy(text):
    _text(_board(), text)


def paste(text):
    with objc.autorelease_pool():
        board = _board()
        if not allowed():
            _text(board, text)      # so it can be pasted by hand
            return False
        if not _readable(board):
            _type(text)
            return True
        before = _save(board)
        _text(board, text, MARKS)
        mine = board.changeCount()
        _press_paste()
        time.sleep(0.5)     # the program reads the clipboard after the key press
        if before and board.changeCount() == mine:      # nobody copied anything meanwhile
            _set(board, before)
        return True

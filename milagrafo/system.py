"""What differs between Windows and a Mac: the keys, typing at the cursor, and the desktop around it."""
import sys

if sys.platform == "darwin":
    from .mac import desk, keys, paste
else:
    from .windows import desk, keys, paste

__all__ = ["desk", "keys", "paste"]

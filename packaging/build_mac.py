"""Makes dist/Milagrafo.dmg on a Mac with an Apple chip: the program, Python and the speech model.

Needs Python 3.12 and the model (packaging/model.py fetches it). Only writes to build/ and dist/.
Not signed by a known developer: the person has to allow it once in System Settings, Privacy & Security."""
import plistlib
import shutil
import subprocess
import sys
import time

from build import BUILD, HERE, MODEL, ROOT, licences, run

PYTHON = BUILD / "venv" / "bin" / "python"
APP = BUILD / "app" / "Milagrafo.app"
VERSION = "1.0.0"
PLIST = {
    "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION, "LSMinimumSystemVersion": "14.0",
    "LSUIElement": True,        # in the menu bar, not in the Dock
    "NSMicrophoneUsageDescription": "Milagrafo listens while you hold the talk key, and writes what you say. The sound never leaves this Mac.",
}


def main():
    if missing := [f for f in MODEL if not (ROOT / "models" / "cohere-nano" / f).is_file()]:
        sys.exit(f"Missing in models/cohere-nano: {', '.join(missing)}")
    if not PYTHON.exists():
        run(sys.executable, "-m", "venv", BUILD / "venv")
    run(PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", ROOT / "requirements.txt", "pyinstaller==6.22.3", "pillow")
    run(PYTHON, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--windowed", "--name", "Milagrafo",
        "--icon", ROOT / "icon.ico", "--osx-bundle-identifier", "com.milagrafo.app", "--exclude-module", "pytest",
        "--exclude-module", "tkinter", "--exclude-module", "PIL",
        "--specpath", BUILD, "--workpath", BUILD / "work", "--distpath", BUILD / "app", ROOT / "Milagrafo.pyw")
    inside = APP / "Contents" / "Resources"
    shutil.copytree(ROOT / "models" / "cohere-nano", inside / "models" / "cohere-nano")
    licences(inside / "licenses")
    for name in ("NOTICE.md", "LICENSE"):
        shutil.copy2(ROOT / name, inside / name)
    info = APP / "Contents" / "Info.plist"
    info.write_bytes(plistlib.dumps(plistlib.loads(info.read_bytes()) | PLIST))
    run("codesign", "--force", "--deep", "--sign", "-", APP)        # Apple chips run nothing without a signature, even an unnamed one
    run("codesign", "--verify", "--deep", "--strict", APP)

    stage, made = BUILD / "dmg", ROOT / "dist" / "Milagrafo.dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir()
    run("ditto", APP, stage / "Milagrafo.app")
    (stage / "Applications").symlink_to("/Applications")
    made.parent.mkdir(exist_ok=True)
    for attempt in range(4):        # hdiutil now and then finds its own disk busy
        try:
            run("hdiutil", "create", "-quiet", "-ov", "-volname", "Milagrafo", "-srcfolder", stage, "-format", "ULFO", made)
            break
        except subprocess.CalledProcessError:
            if attempt == 3:
                raise
            time.sleep(5)
    print(f"{made}  {made.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()

"""Makes dist/Milagrafo-Setup.exe: the program, Python and the speech model in one installer.

Needs Python 3.12, the model in models/cohere-nano (see NOTICE.md) and Inno Setup 6. Only writes to build/ and dist/."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD, HERE = ROOT / "build", ROOT / "packaging"
PYTHON = BUILD / "venv" / "Scripts" / "python.exe"
MODEL = ["manifest.json", "tokenizer.json", "frontend.f32"] + [
    f"{part}/model.onnx{end}" for part in ("encoder", "cache_init", "decoder") for end in ("", ".data")]
SHIPPED = ("numpy", "onnxruntime", "pyside6", "shiboken6", "sounddevice", "pywin32", "pyobjc", "cffi", "flatbuffers", "protobuf",
           "packaging", "pyinstaller-")


def run(*cmd):
    subprocess.run([str(c) for c in cmd], check=True, cwd=ROOT)


def inno():
    for base in (os.environ["LOCALAPPDATA"] + "/Programs", os.environ["ProgramFiles(x86)"], os.environ["ProgramFiles"]):
        if (at := Path(base) / "Inno Setup 6" / "ISCC.exe").exists():
            return at
    sys.exit("Inno Setup 6 is missing: winget install JRSoftware.InnoSetup")


def licences(to):
    """The licence texts of everything inside the installer."""
    shutil.copytree(HERE / "licenses", to, dirs_exist_ok=True)
    venv = BUILD / "venv"
    python = venv / ("bin/python" if sys.platform == "darwin" else "Scripts/python.exe")
    site = next(venv.glob("[Ll]ib/python3*/site-packages"), venv / "Lib" / "site-packages")
    for info in site.glob("*.dist-info"):
        if info.name.lower().startswith(SHIPPED):
            for f in info.rglob("*"):
                if f.is_file() and f.name.lower().startswith(("license", "licence", "copying", "notice")):
                    out = to / info.name.removesuffix(".dist-info") / f.relative_to(info)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, out)
    for name in ("LICENSE", "ThirdPartyNotices.txt"):
        if (f := site / "onnxruntime" / name).exists():
            (to / "onnxruntime").mkdir(exist_ok=True)
            shutil.copy2(f, to / "onnxruntime" / name)
    base = Path(subprocess.run([python, "-c", "import sys; print(sys.base_prefix)"], capture_output=True, text=True, check=True).stdout.strip())
    shutil.copy2(next(f for f in (base / "LICENSE.txt", base / "lib" / "python3.12" / "LICENSE.txt") if f.is_file()), to / "Python.txt")


def main():
    compiler = inno()
    if missing := [f for f in MODEL if not (ROOT / "models" / "cohere-nano" / f).is_file()]:
        sys.exit(f"Missing in models/cohere-nano: {', '.join(missing)}")
    if not PYTHON.exists():
        run(sys.executable, "-m", "venv", BUILD / "venv")
    run(PYTHON, "-m", "pip", "install", "-q", "--disable-pip-version-check", "-r", ROOT / "requirements.txt", "pyinstaller==6.22.3")
    run(PYTHON, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--windowed", "--name", "Milagrafo",
        "--icon", ROOT / "icon.ico", "--exclude-module", "pytest", "--exclude-module", "tkinter",
        "--specpath", BUILD, "--workpath", BUILD / "work", "--distpath", BUILD / "app", ROOT / "Milagrafo.pyw")
    licences(BUILD / "app" / "Milagrafo" / "licenses")
    for name in ("NOTICE.md", "LICENSE"):
        shutil.copy2(ROOT / name, BUILD / "app" / "Milagrafo" / name)
    run(compiler, "/Qp", HERE / "Milagrafo.iss")
    made = ROOT / "dist" / "Milagrafo-Setup.exe"
    print(f"{made}  {made.stat().st_size / 1e6:.0f} MB")


if __name__ == "__main__":
    main()

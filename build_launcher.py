"""Build the simple geometric icon; compile Launcher.cs with Windows csc."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import subprocess
import sys
import tempfile
import zipfile

root = Path(__file__).resolve().parent
compiler = Path('C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe')


def build_support_files():
    image = Image.new('RGBA', (256,256), '#111b22')
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((8,8,248,248), radius=48, fill='#172733', outline='#f0c674', width=7)
    font = ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf', 166)
    draw.text((128,115), 'C', anchor='mm', font=font, fill='#f0c674')
    # Three sound bars distinguish this from a document or game shortcut.
    for x, height in ((167,22),(187,38),(207,54)):
        draw.rounded_rectangle((x,191-height//2,x+10,191+height//2),radius=5,fill='#f4f0e7')
    image.save(root / 'cain.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
    speech_dir = root / 'cain'
    speech_assembly = compiler.parent / 'WPF' / 'System.Speech.dll'
    subprocess.run([str(compiler), '/nologo', '/target:exe', '/platform:x64',
                    '/reference:' + str(speech_assembly), '/out:' + str(speech_dir / 'WindowsSpeech.exe'),
                    str(speech_dir / 'WindowsSpeech.cs')], check=True)


def build_launcher():
    # Application files, plus the source and build script of its compiled
    # parts, so the transferable executable carries its complete source.
    files = [root / name for name in (
        "run.py", "launch.ps1", "sign-in.ps1", "requirements.txt", "cain.ico",
        "README.md", "LICENSE", "CAIN.cmd", "SETUP.cmd", "SIGN_IN.cmd", "DOCTOR.cmd",
        "Launcher.cs", "build_launcher.py")]
    package = root / "cain"
    files.extend(sorted(package.glob("*.py")))
    files.extend(package / name for name in ("diablo-reference.md", "runewords.json",
                                             "WindowsSpeech.cs", "WindowsSpeech.exe"))
    with tempfile.TemporaryDirectory() as temporary:
        payload = Path(temporary) / "app.zip"
        with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in files:
                bundle.write(path, path.relative_to(root).as_posix())
        subprocess.run([str(compiler), "/nologo", "/target:winexe",
                        "/reference:System.Windows.Forms.dll", "/reference:System.IO.Compression.dll",
                        "/reference:System.IO.Compression.FileSystem.dll",
                        "/resource:" + str(payload) + ",Cain.application.zip",
                        "/win32icon:" + str(root / "cain.ico"), "/out:" + str(root / "Cain.exe"),
                        str(root / "Launcher.cs")], check=True)


if __name__ == "__main__":
    if "--launcher-only" not in sys.argv:
        build_support_files()
    build_launcher()

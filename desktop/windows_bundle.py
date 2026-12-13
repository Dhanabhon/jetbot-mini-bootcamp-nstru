"""Package the Windows binary, WebView loader and local demo. Run after cross-windows.sh."""
import hashlib
import os
from pathlib import Path
import shutil
import sys
import tempfile
from urllib.request import urlretrieve
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / ".demo-env" / "windows"
PYTHON = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"
ARCHIVES = {
    "python.zip": "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",
    "numpy-2.2.6-cp312-cp312-win_amd64.whl": "c1f9540be57940698ed329904db803cf7a402f3fc200bfe599334c9bd84a40b2",
    "opencv_python_headless-4.12.0.88-cp37-abi3-win_amd64.whl": "86b413bdd6c6bf497832e346cd5371995de148e579b9774f8eba686dee3f5528",
}


def package(output):
    CACHE.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "JetBot-Studio"
        runtime = folder / "demo-runtime"
        runtime.mkdir(parents=True)
        for name, digest in ARCHIVES.items():
            archive = CACHE / name
            if not archive.exists():
                if name == "python.zip":
                    urlretrieve(PYTHON, archive)
                else:
                    import subprocess
                    subprocess.check_call([sys.executable, "-m", "pip", "download", "--only-binary=:all:",
                        "--platform", "win_amd64", "--python-version", "312", "--implementation", "cp",
                        "--abi", "cp312", "--dest", str(CACHE), "numpy==2.2.6","opencv-python-headless==4.12.0.88"])
            if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
                raise ValueError(name)
            with ZipFile(archive) as src:
                src.extractall(runtime)
        for name in ("JetBot-Studio.exe", "WebView2Loader.dll"):
            shutil.copy(ROOT / "src-tauri/target/windows" / name, folder)
        (runtime / "desktop/src").mkdir(parents=True)
        shutil.copy(ROOT / "src/tooltip.js", runtime / "desktop/src")
        shutil.copy(ROOT.parent / "studio_demo.py", runtime)
        shutil.copytree(ROOT.parent / "jetbot_nstru", runtime / "jetbot_nstru",
                        ignore=lambda _, names: [n for n in names if n != "app" and not n.endswith(".py")])
        shutil.copy(ROOT.parent / "LICENSE", folder)
        (folder / "README.txt").write_text("แตกไฟล์ทั้งชุดก่อน เปิด JetBot-Studio.exe บน Windows 11 x64 ที่มี WebView2\n"
            "ทดลองได้โดยกด เปิดสนามจำลอง ห้ามแยกไฟล์ exe ออกจากโฟลเดอร์นี้\n", encoding="utf-8-sig")
        return shutil.make_archive(os.fspath(output), "zip", temp, folder.name)


if __name__ == "__main__":
    print(package(Path(sys.argv[1]).resolve()))

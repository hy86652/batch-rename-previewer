"""构建 Windows 发布包：测试过的源码 → dist/*.zip 和 SHA-256 校验文件。

用法：uv run python packaging/build.py
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "dist" / "BatchRenamePreviewer"
sys.path.insert(0, str(ROOT / "src"))

from rename_previewer import __version__  # noqa: E402


def main() -> None:
    subprocess.run(
        [
            *(sys.executable, "-m", "PyInstaller", str(ROOT / "packaging/rename_previewer.spec")),
            *("--noconfirm", "--log-level", "WARN"),
            *("--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build")),
        ],
        check=True,
    )

    licenses = APP / "licenses"
    licenses.mkdir()
    shutil.copy(ROOT / "LICENSE", licenses / "BatchRenamePreviewer-MIT.txt")
    shutil.copy(ROOT / "THIRD_PARTY_NOTICES.md", licenses)
    for text in (ROOT / "packaging" / "licenses").glob("*.txt"):
        shutil.copy(text, licenses)
    shutil.copy(Path(sys.base_prefix) / "LICENSE.txt", licenses / "Python.txt")

    # 自检：打包后的程序必须能真正打开窗口并正常退出
    with tempfile.TemporaryDirectory() as data:
        environment = os.environ | {"RENAME_PREVIEWER_DATA_DIR": data}
        subprocess.run(
            [str(APP / "BatchRenamePreviewer.exe"), "--smoke-test"],
            check=True,
            timeout=60,
            env=environment,
        )

    name = f"BatchRenamePreviewer-{__version__}-windows-x64"
    archive = Path(shutil.make_archive(str(ROOT / "dist" / name), "zip", APP.parent, APP.name))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    checksum = f"{digest}  {archive.name}\n".encode("ascii")
    archive.with_suffix(".zip.sha256").write_bytes(checksum)
    print(f"{archive}  {archive.stat().st_size / 1e6:.1f} MB\nSHA-256 {digest}")


if __name__ == "__main__":
    main()

# PyInstaller 配置：uv run pyinstaller packaging/rename_previewer.spec --noconfirm
from pathlib import Path

ROOT = Path(SPECPATH).parent
ASSETS = ROOT / "src" / "rename_previewer" / "assets"

analysis = Analysis(
    [str(ROOT / "src" / "rename_previewer" / "__main__.py")],
    pathex=[str(ROOT / "src")],
    datas=[(str(ASSETS / "icon.png"), "rename_previewer/assets")],
    excludes=["tkinter", "unittest", "pydoc", "ssl", "_ssl", "_hashlib", "PySide6.QtNetwork"],
)

# 去掉用不到的大文件：软件 OpenGL、Qt 自带翻译、PDF/SVG/网络等插件
UNUSED = (
    "opengl32sw",
    "qt6network",
    "qt6pdf",
    "qt6svg",
    "qt6qml",
    "qt6quick",
    "qt6virtualkeyboard",
    "qtvirtualkeyboard",
    "plugins/tls",
    "plugins/networkinformation",
    "plugins/generic",
    "qpdf",
    "qsvg",
    "pyside6/translations",
    "pyside6/qtnetwork",
)


def needed(entry):
    name = entry[0].replace("\\", "/").lower()
    return not any(part in name for part in UNUSED)


analysis.binaries = [entry for entry in analysis.binaries if needed(entry)]
analysis.datas = [entry for entry in analysis.datas if needed(entry)]

exe = EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    exclude_binaries=True,
    name="BatchRenamePreviewer",
    icon=str(ASSETS / "icon.ico"),
    console=False,
    upx=False,
)
COLLECT(exe, analysis.binaries, analysis.datas, name="BatchRenamePreviewer", upx=False)

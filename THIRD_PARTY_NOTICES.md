# 第三方组件说明

本程序自身的代码以 MIT 许可证发布。Windows 发布包中还包含以下组件，它们各自适用自己的许可证，全文位于发布包的 `licenses` 文件夹。

| 组件 | 用途 | 许可证 | 源代码 |
| --- | --- | --- | --- |
| Qt 6（Core、Gui、Widgets） | 界面 | LGPL-3.0 | <https://download.qt.io/official_releases/qt/> |
| PySide6 / Shiboken6 | Qt 的 Python 接口 | LGPL-3.0 | <https://download.qt.io/official_releases/QtForPython/> |
| Python | 运行环境 | PSF License | <https://www.python.org/downloads/source/> |
| PyInstaller 启动程序 | 打包 | GPL-2.0，附允许打包任意程序的例外条款 | <https://github.com/pyinstaller/pyinstaller> |

Qt 和 PySide6 以独立的 DLL / PYD 文件形式放在 `_internal\PySide6` 与 `_internal\shiboken6` 中，未做修改。你可以用接口兼容的版本替换这些文件。

# Batch Rename Previewer

[简体中文](README.zh-CN.md)

Drop in some files, say how you want to rename them, and check the new names before anything changes. **If it's not right, undo it.**

You don't need the command line or regular expressions. Everything happens on your computer, with no network access. The app is available in English and Simplified Chinese, and follows the Windows light or dark setting.

![Simple mode in dark appearance, with the new name of every file listed](docs/en-simple-dark.png)

## Two ways to work

**Simple** does one thing at a time:

| What you want | Example |
| --- | --- |
| New name | `IMG_2041.jpg`, `IMG_2042.jpg` → `Trip 01.jpg`, `Trip 02.jpg` |
| Add text | `Report.docx` → `2026_Report.docx` |
| Replace | `Beach sunset.png` → `Beach-sunset.png` |
| Remove | `Beach (1).png` → `Beach.png` |
| Number | `List.xlsx` → `01_List.xlsx` |
| Date | `Group.jpg` → `2026-03-05_Group.jpg` |
| Case | `Notes.txt` → `notes.txt` |

**Advanced** combines several rules in any order. You can also save rules as presets, filter files, set the number format, and change extensions. Switch at the top right; what you were doing comes with you.

![Advanced mode, with rules on the left and the preview on the right](docs/en-advanced-dark.png)

**Need one name to be different?** In either mode, double-click a new name and type. Press Tab to go to the next one.

![Editing a single new name in the list](docs/en-edit-dark.png)

## Install

**Requirements:** 64-bit Windows 10 (version 1809 or later) or Windows 11.

1. Download `BatchRenamePreviewer-<version>-windows-x64.zip` from [Releases](../../releases).
2. Right-click the file and choose **Extract All**. Don't run the app from inside the zip file.
3. Open the extracted folder and double-click `BatchRenamePreviewer.exe`.

The app isn't code-signed, so Windows may warn you the first time. If you downloaded it from this repository's Releases page, choose **More info**, then **Run anyway**.

## Use

1. **Add files.** Drag files or a folder into the window, or choose them.
2. **Say what to change.** The list shows each new name right away, with the changed part in blue. Text that will be removed is crossed out in the current name.
3. **Choose Rename.** The app asks again only if extensions will change or the files are in a system folder.
4. **Choose Undo if you change your mind.** You see what will be restored first. Undo also works after you close and reopen the app.

A file with a problem keeps its name and doesn't stop the others. Select it to see how to fix it.

### Good to know

- **Extensions stay the same by default.** To change them, use **Apply to** on a rule in Advanced mode.
- **Numbers follow the order of the list.** You can sort by date modified instead. Files you clear don't use up a number.
- **If several files would get the same name**, turn on **Number duplicates** to add (2), (3), and so on.
- **Names you type yourself stay put** when you change the rules. To go back, right-click the file and choose **Undo my edit**.
- **For photos, choose Date taken** instead of the date modified, which can change when a photo is copied or edited. Files with no date taken are skipped.
- **A folder means just that folder.** If it has subfolders, **Include subfolders** appears at the top.
- **Hidden files aren't listed**, but the app still checks for conflicts with their names.
- To export the preview or the results as CSV, open the **⋯** menu.

| Shortcut | Action |
| --- | --- |
| Ctrl+O | Choose files |
| Ctrl+Shift+O | Choose a folder |
| F2 | Edit the highlighted file's new name |
| Ctrl+Enter | Rename |
| Ctrl+Z | Undo the last rename (in a text box, undoes typing) |
| Ctrl+E | Export as CSV |
| F5 | Refresh files |

## Safety and privacy

- The app never deletes, moves, or overwrites files.
- Renaming a batch isn't all-or-nothing. If you stop partway or a file fails, the files already renamed keep their new names, and the results list each one.
- If the app or computer stops unexpectedly, the app tells you what happened the next time you open it. A file left with a temporary name can be restored.
- The undo history holds folder paths, old and new names, times, and progress, never file contents. It's stored in `%LOCALAPPDATA%\BatchRenamePreviewer\history` and is never deleted automatically.

- To find the date taken, the app reads that information from your photos on this computer. It does this only when you choose **Date taken**.
- Presets hold only the rules, including any text you typed in them. They're stored in `%LOCALAPPDATA%\BatchRenamePreviewer\recipes.json`.

## Known limits

- You can undo only the most recent rename.
- The app renames files, not folders.
- A file is skipped if its new full path would be longer than 259 characters.
- After a sudden power loss, the last few files may be missing from the undo history.
- In exported CSV files, a name that starts with `=`, `+`, `-`, or `@` gets a leading apostrophe so that Excel doesn't treat it as a formula.
- Date taken works with JPEG, HEIC, AVIF, TIFF, and DNG, NEF, CR2, ARW, and PEF raw photos. It doesn't work with videos, PNG files, or photos that are only online, such as OneDrive files you haven't downloaded.
- Only Windows is supported.

## Build from source

Install [uv](https://docs.astral.sh/uv/getting-started/installation/), then run:

```powershell
uv sync                              # install dependencies
uv run rename-previewer              # run the app
uv run pytest                        # run the tests
uv run ruff check .                  # check the code
uv run python packaging/build.py     # build the release package in dist/
```

Built with Python 3.12+, PySide6 (Qt 6), and PyInstaller. The renaming logic is in `src/rename_previewer/core` and doesn't depend on the interface. All interface text is in `src/rename_previewer/catalog.py`.

To prepare a release, update the version in `src/rename_previewer/__init__.py` and push a matching tag, such as `v0.2.0`. GitHub Actions runs the tests and builds the package, which you then attach to a release yourself.

## License

[MIT](LICENSE). Bundled components such as Qt and PySide6 have their own licenses; see the [third-party notices](THIRD_PARTY_NOTICES.md).

The design draws on principles collected in [apple-design-skill](https://github.com/dickwu/apple-design-skill) (MIT). This project uses no Apple fonts, icons, or artwork, and isn't affiliated with Apple.

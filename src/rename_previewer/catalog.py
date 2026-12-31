"""全部界面文字：{键: (中文, 英文)}。英文需要区分单复数时写成 (单数, 复数)，由参数 n 决定。"""

from __future__ import annotations

CATALOG: dict[str, tuple[str, str | tuple[str, str]]] = {
    "app.name": ("批量文件改名预览器", "Batch Rename Previewer"),
    # 名称检查
    "name.empty": (
        "新名称是空的。请减少删除的字符数，或添加一些文字。",
        "The new name is empty. Remove fewer characters, or add some text.",
    ),
    "name.only_extension": (
        "新名称是空的（只剩扩展名）。请减少删除的字符数，或添加一些文字。",
        "Only the extension is left. Remove fewer characters, or add some text.",
    ),
    "name.invalid": (
        "新名称包含系统不允许的字符：{chars}。请换成别的字符。",
        "Windows doesn't allow these characters in a name: {chars}. Use different ones.",
    ),
    "name.control": (
        "新名称包含看不见的控制字符（如换行、制表符）。请重新输入文字。",
        "The new name contains an invisible character, such as a tab or line break. "
        "Type the text again.",
    ),
    "name.trailing": (
        "新名称不能以空格或句点结尾。请去掉结尾的空格或句点。",
        "A name can't end with a space or a period. Remove it from the end.",
    ),
    "name.reserved": (
        "“{name}”是 Windows 保留的名称，不能使用。请换一个名称。",
        "“{name}” is reserved by Windows. Use a different name.",
    ),
    "name.too_long": (
        "新名称太长（超过 {limit} 个字符）。请缩短要添加的文字。",
        "The new name is longer than {limit} characters. Shorten the text you're adding.",
    ),
    "name.path_too_long": (
        "完整路径会超过 {limit} 个字符，很多软件将打不开它。"
        "请缩短新名称，或把文件夹移到更浅的位置。",
        "The full path would be longer than {limit} characters, and many apps couldn't open it. "
        "Shorten the name, or move the folder closer to the drive root.",
    ),
    # 预览
    "plan.excluded": ("你取消了勾选，保留原名。", "Not selected, so it keeps its name."),
    "plan.unchanged": ("名称没有变化。", "The name doesn't change."),
    "plan.extension": (
        "扩展名会改变，文件可能无法直接双击打开。",
        "The extension changes, so the file might not open with a double-click.",
    ),
    "plan.occupied": (
        "文件夹里已经有同名的文件或文件夹。请换一个名称，或先处理那一个。",
        "The folder already has an item with this name. "
        "Use a different name, or rename that one first.",
    ),
    "plan.occupied_case": (
        "与已有的“{existing}”只有大小写不同，Windows 会当成同名。请换一个名称。",
        "This differs from “{existing}” only in capitalization, and Windows treats them as "
        "the same name. Use a different name.",
    ),
    "plan.duplicate": (
        "这批文件中有 {n} 个会得到相同的新名称。勾选下方的“重名自动加序号”就能区分。",
        "{n} files would get this same name. Turn on “Number duplicates” to tell them apart.",
    ),
    "plan.duplicate_case": (
        "这批文件中有 {n} 个的新名称只有大小写不同，Windows 会当成同名。"
        "勾选下方的“重名自动加序号”就能区分。",
        "{n} files would get names that differ only in capitalization, which Windows treats as "
        "the same. Turn on “Number duplicates” to tell them apart.",
    ),
    "plan.holder_blocked": (
        "“{name}”这次无法改名，会继续占用这个名称。请先解决那个文件的问题。",
        "“{name}” can't be renamed, so it still uses this name. Fix that file first.",
    ),
    "plan.no_modified_time": (
        "读不到这个文件的修改时间，无法添加日期。可以改用今天的日期。",
        "The file's modified date can't be read. Use today's date instead.",
    ),
    "plan.no_taken_time": (
        "这个文件里没有拍摄时间。它可能不是照片，信息在传输时丢失了，或者还没从云端下载。"
        "可以改用文件的修改时间。",
        "This file has no date taken. It may not be a photo, the information may have been "
        "removed, or the file may not be downloaded yet. Use the date modified instead.",
    ),
    "plan.drive_root": (
        "这里是磁盘根目录，可能有系统或其他程序需要的文件。",
        "This is the root of a drive. It may hold files that Windows or other apps need.",
    ),
    "plan.system_folder": (
        "这里是系统或程序文件夹，改名可能导致软件或 Windows 无法正常工作。",
        "This is a system or program folder. Renaming files here can break apps or Windows.",
    ),
    # 规则
    "rule.set_name": ("统一命名", "Set name"),
    "rule.add_text": ("添加文字", "Add text"),
    "rule.remove_chars": ("删除字符", "Remove characters"),
    "rule.remove_brackets": ("删除括号内容", "Remove brackets"),
    "rule.replace_text": ("查找并替换", "Find and replace"),
    "rule.add_number": ("添加编号", "Add number"),
    "rule.change_case": ("更改大小写", "Change case"),
    "rule.add_date": ("添加日期或时间", "Add date or time"),
    "hint.set_name": (
        "请输入新名称，否则这条规则不起作用。",
        "Enter a name. Until then, this rule does nothing.",
    ),
    "hint.add_text": (
        "请输入要添加的文字，否则这条规则不起作用。",
        "Enter the text to add. Until then, this rule does nothing.",
    ),
    "hint.remove_chars": (
        "删除数量为 0，这条规则不起作用。",
        "The count is 0, so this rule does nothing.",
    ),
    "hint.replace_text": (
        "请输入要查找的文字，否则这条规则不起作用。",
        "Enter the text to find. Until then, this rule does nothing.",
    ),
    "hint.spaces": ("正在查找 {n} 个空格。", ("Finding 1 space.", "Finding {n} spaces.")),
    "hint.disabled": (
        "已停用，勾选标题即可启用。",
        "Turned off. Select the checkbox to turn it on.",
    ),
    "preset.prefix": ("给文件名加前缀", "Add a prefix"),
    "preset.prefix_text": ("新_", "New_"),
    "preset.spaces": ("空格换成下划线", "Replace spaces with underscores"),
    "preset.number": ("按顺序编号", "Number in order"),
    "preset.lower": ("名称统一小写（扩展名不变）", "Lowercase names, keep extensions"),
    "preset.date": ("开头加上修改日期", "Start with the modified date"),
    "preset.taken": ("开头加上照片拍摄日期", "Start with the photo's date taken"),
    "preset.brackets": ("去掉括号内容，如“(1)”", "Remove brackets, such as “(1)”"),
    # 字段
    "field.name": ("新名称", "New name"),
    "field.name_example": ("例如：旅行", "For example, Trip"),
    "field.text": ("文字", "Text"),
    "field.text_example": ("例如：2026_", "For example, 2026_"),
    "field.position": ("位置", "Position"),
    "field.start": ("开头", "Start"),
    "field.end": ("结尾", "End"),
    "field.count": ("删除几个", "Characters"),
    "field.removal": ("删除什么", "What to remove"),
    "field.removed_text": ("要删除的文字", "Text to remove"),
    "field.removed_example": ("例如：副本", "For example, copy"),
    "field.find": ("查找", "Find"),
    "field.replacement": ("替换为", "Replace with"),
    "field.replacement_empty": ("留空表示删除", "Leave empty to delete"),
    "field.match_case": ("区分大小写", "Match case"),
    "field.first_number": ("起始编号", "Start at"),
    "field.digits": ("最少位数", "Minimum digits"),
    "field.separator": ("分隔符", "Separator"),
    "field.restart": ("每个文件夹重新编号", "Restart in each folder"),
    "field.style": ("改成", "Change to"),
    "field.date_source": ("使用", "Use"),
    "field.date_format": ("格式", "Format"),
    "field.scope": ("作用于", "Apply to"),
    "field.order": ("编号顺序", "Order"),
    "case.lower": ("全部小写", "lowercase"),
    "case.upper": ("全部大写", "UPPERCASE"),
    "case.title": ("每个单词首字母大写", "Capitalize Each Word"),
    "case.sentence": ("只有第一个字母大写", "Capitalize the first letter"),
    "date.modified": ("文件的修改时间", "Date modified"),
    "date.taken": ("照片的拍摄时间", "Date taken (photos)"),
    "date.now": ("现在的时间", "Current date"),
    "removal.text": ("指定的文字", "Specific text"),
    "removal.start": ("开头几个字", "First characters"),
    "removal.end": ("结尾几个字", "Last characters"),
    "removal.brackets": ("括号和里面的内容", "Brackets and their contents"),
    "scope.stem": ("文件名（扩展名不变）", "Name only"),
    "scope.extension": ("只改扩展名", "Extension only"),
    "scope.full": ("文件名和扩展名", "Name and extension"),
    # 系统错误
    "error.not_found": (
        "找不到这个项目，它可能已被移动、删除或改名。请重新读取后再试。",
        "This item can't be found. It may have been moved, deleted, or renamed. "
        "Refresh and try again.",
    ),
    "error.denied": (
        "没有权限修改。可能是文件正被使用，或文件夹受系统保护。"
        "请关闭相关程序，或换一个你有权限的文件夹。",
        "You don't have permission. The file may be open, or the folder may be protected. "
        "Close any app that uses it, or choose another folder.",
    ),
    "error.exists": (
        "目标名称已经被占用，为避免覆盖没有改名。请换一个名称。",
        "The name is already taken, so the file was left alone to avoid overwriting. "
        "Use a different name.",
    ),
    "error.too_long": (
        "名称或路径太长。请缩短名称，或把文件夹移到更浅的位置。",
        "The name or path is too long. Shorten the name, or move the folder closer to the "
        "drive root.",
    ),
    "error.full": (
        "磁盘空间不足。请清理一些空间后再试。",
        "The disk is full. Free up some space and try again.",
    ),
    "error.read_only": (
        "磁盘是只读的（写保护）。请解除写保护后再试。",
        "The disk is write-protected. Turn off write protection and try again.",
    ),
    "error.io": (
        "读写磁盘时出错，磁盘可能有故障或已断开。请检查连接，并尽快备份重要文件。",
        "The disk couldn't be read or written. Check the connection, and back up important "
        "files soon.",
    ),
    "error.network": (
        "无法访问网络位置。请检查网络连接后再试。",
        "The network location can't be reached. Check your connection and try again.",
    ),
    "error.in_use": (
        "文件正被其他程序使用。请关闭打开它的程序后再试。",
        "The file is open in another app. Close that app and try again.",
    ),
    "error.not_ready": (
        "磁盘没有准备好。请检查磁盘或 U 盘是否已连接。",
        "The disk isn't ready. Check that the drive is connected.",
    ),
    "error.bad_name": (
        "名称中有系统不允许的字符。请修改后再试。",
        "The name contains characters Windows doesn't allow. Change it and try again.",
    ),
    "error.cloud": (
        "云盘程序没有运行，无法修改这个在线文件。请启动云盘（如 OneDrive）后再试。",
        "This online file can't be changed because the cloud app isn't running. "
        "Start it (for example, OneDrive) and try again.",
    ),
    "error.other": (
        "系统拒绝了这次操作（错误代码 {code}：{detail}）。文件保持原样。",
        "Windows refused the change (error {code}: {detail}). The file is unchanged.",
    ),
    # 执行
    "run.stopped": (
        "你停止了操作，这个文件保留原名。",
        "You stopped before this file, so it keeps its name.",
    ),
    "run.journal": (
        "撤销记录写不进磁盘（可能空间不足），为安全起见已停止，这个文件保留原名。",
        "The undo record couldn't be saved, possibly because the disk is full. "
        "Renaming stopped to be safe, and this file keeps its name.",
    ),
    "run.folder_unreadable": (
        "打不开所在文件夹。{reason}",
        "The folder can't be opened. {reason}",
    ),
    "run.vanished": (
        "预览之后，这个文件被移动、删除或改名了。请重新读取。",
        "This file was moved, deleted, or renamed after the preview. Refresh the list.",
    ),
    "run.changed": (
        "预览之后文件夹有变化：{reason}",
        "The folder changed after the preview. {reason}",
    ),
    "run.chain_blocked": (
        "“{name}”没能改名，仍占用着需要的名称，所以这个文件也保留原名。",
        "“{name}” couldn't be renamed and still uses the name this file needs, "
        "so this file keeps its name.",
    ),
    "run.swap_stuck": (
        "互换名称时中断，也没能恢复。它现在的名称是“{name}”，内容没有变化。"
        "重新打开本程序可以再次尝试恢复。",
        "Swapping names was interrupted and couldn't be reversed. The file is now named "
        "“{name}”, and its contents are unchanged. Reopen this app to try restoring it.",
    ),
    "run.swap_reverted": (
        "需要与“{name}”等文件互换名称，但其中一个没能改名，所以整组都恢复成了原名。",
        "This file was swapping names with “{name}”, but one of them couldn't be renamed, "
        "so the whole group got its original names back.",
    ),
    "run.unencodable": (
        "名称中有系统无法处理的字符，文件保持原样。",
        "The name contains characters Windows can't handle. The file is unchanged.",
    ),
    "run.temporary": ("改名未完成", "rename-unfinished"),
    "undo.missing": (
        "找不到这个文件，它可能在改名之后又被移动、删除或改名了。",
        "This file can't be found. It may have been moved, deleted, or renamed since.",
    ),
    "undo.conflict": ("无法恢复：{reason}", "Can't restore this one. {reason}"),
    # 表格与 CSV
    "column.old": ("原文件名", "Current name"),
    "column.new": ("新文件名", "New name"),
    "column.folder": ("所在文件夹", "Folder"),
    "column.status": ("状态", "Status"),
    "column.message": ("说明", "Details"),
    "column.now": ("现在的名称", "Current name"),
    "column.restored": ("将恢复为", "Restores to"),
    "status.ready": ("将改名", "Will rename"),
    "status.manual": ("将改名（手动修改）", "Will rename (edited)"),
    "status.unchanged": ("无变化", "No change"),
    "status.excluded": ("未勾选", "Not selected"),
    "status.blocked": ("有问题，跳过", "Problem, skipped"),
    "status.success": ("成功", "Done"),
    "status.skipped": ("已跳过", "Skipped"),
    "status.failed": ("失败", "Failed"),
    "status.with_reason": ("{status}：{reason}", "{status}: {reason}"),
    "table.name": ("文件列表", "File list"),
    "table.check_all": ("全部勾选", "Select all files"),
    "table.check_none": ("全部取消勾选", "Clear all files"),
    "table.only_selected": ("只勾选选中的行", "Select only highlighted rows"),
    "table.edit": ("修改新名称", "Edit new name"),
    "table.reset": ("恢复自动名称", "Undo my edit"),
    "table.edit_tip": ("双击可以单独修改这个名称", "Double-click to edit this name"),
    # 顶部
    "open.button": ("打开", "Open"),
    "open.files": ("选择文件…", "Choose files…"),
    "open.folder": ("选择文件夹…", "Choose folder…"),
    "open.files_title": ("选择要改名的文件", "Choose files to rename"),
    "open.folder_title": ("选择要处理的文件夹", "Choose a folder"),
    "open.all_files": ("所有文件", "All files"),
    "source.files": ("{n} 个文件", ("1 file", "{n} files")),
    "source.places": ("来自多个位置", "From several locations"),
    "source.subfolders": ("包含子文件夹", "Include subfolders"),
    "mode.label": ("模式", "Mode"),
    "mode.simple": ("简单", "Simple"),
    "mode.advanced": ("进阶", "Advanced"),
    "mode.simple_tip": ("一次做一件事", "Do one thing at a time"),
    "mode.advanced_tip": (
        "组合多条规则，筛选文件",
        "Combine rules and filter files",
    ),
    "undo.button": ("撤销", "Undo"),
    "undo.tip": (
        "撤销最近一次改名（{n} 个文件）",
        ("Undo the last rename (1 file)", "Undo the last rename ({n} files)"),
    ),
    "undo.none": ("目前没有可以撤销的改名", "Nothing to undo"),
    "language.tip": ("切换语言 / Change language", "Change language / 切换语言"),
    "more.tip": ("更多选项", "More options"),
    "more.reload": ("重新读取文件", "Refresh files"),
    "more.export_preview": ("导出预览为 CSV…", "Export preview as CSV…"),
    "more.export_result": ("导出结果为 CSV…", "Export results as CSV…"),
    "more.history": ("打开撤销记录所在文件夹", "Open undo history folder"),
    "more.about": ("关于", "About"),
    "more.about_qt": ("关于 Qt", "About Qt"),
    # 简单模式
    "task.label": ("想做什么", "What to do"),
    "task.name": ("统一命名", "New name"),
    "task.text": ("添加文字", "Add text"),
    "task.replace": ("替换文字", "Replace"),
    "task.remove": ("删除文字", "Remove"),
    "task.number": ("添加编号", "Number"),
    "task.date": ("添加日期", "Date"),
    "task.case": ("大小写", "Case"),
    # 进阶模式
    "rules.title": ("改名规则", "Rules"),
    "rules.add": ("添加规则", "Add rule"),
    "rules.presets": ("常用方案", "Presets"),
    "rules.clear": ("清除全部规则", "Remove all rules"),
    "rules.up": ("上移", "Move up"),
    "rules.down": ("下移", "Move down"),
    "rules.remove": ("删除这条规则", "Remove this rule"),
    "rules.empty": (
        "还没有规则。从“常用方案”选一个现成的，或自己添加。\n\n规则从上到下依次执行。",
        "No rules yet. Pick a preset, or add your own.\n\nRules run from top to bottom.",
    ),
    "recipe.save": ("保存当前规则…", "Save these rules…"),
    "recipe.delete": ("删除方案", "Delete preset"),
    "recipe.title": ("保存为常用方案", "Save as preset"),
    "recipe.name": ("给这个方案起个名字：", "Name this preset:"),
    "recipe.accept": ("保存", "Save"),
    "recipe.replace": (
        "已经有叫“{name}”的方案。要用现在的规则替换它吗？",
        "A preset named “{name}” already exists. Replace it with these rules?",
    ),
    "recipe.replace_accept": ("替换", "Replace"),
    "recipe.replace_detail": ("原来的方案会被覆盖。", "The old preset will be lost."),
    "recipe.saved": ("已保存方案“{name}”", "Saved preset “{name}”"),
    "recipe.saved_text": (
        "以后在“常用方案”里就能找到它。",
        "You can find it under Presets.",
    ),
    "recipe.deleted": ("已删除方案“{name}”", "Deleted preset “{name}”"),
    "recipe.failed": ("无法更新方案", "Presets can't be updated"),
    "recipe.damaged": (
        "方案文件的内容已损坏，为避免覆盖没有写入。文件位置：{path}",
        "The presets file is damaged, so it was left alone. It's at {path}",
    ),
    "filter.all": ("全部文件", "All files"),
    "filter.extension": ("按扩展名", "By extension"),
    "filter.keyword": ("按名称关键词", "By name"),
    "filter.mode": ("筛选方式", "Filter"),
    "filter.text": ("筛选内容", "Filter text"),
    "filter.extension_example": ("例如：jpg, png", "For example, jpg, png"),
    "filter.keyword_example": ("文件名中包含的文字", "Text in the file name"),
    "filter.hidden": ("显示隐藏文件", "Show hidden files"),
    "sort.label": ("排序", "Sort"),
    "sort.name": ("按名称", "By name"),
    "sort.oldest": ("修改时间：从旧到新", "Oldest first"),
    "sort.newest": ("修改时间：从新到旧", "Newest first"),
    # 页面状态
    "empty.title": ("把文件或文件夹拖到这里", "Drop files or a folder here"),
    "empty.text": (
        "先看到新名称，再决定要不要改。改错了可以撤销。",
        "See every new name before anything changes. You can always undo.",
    ),
    "empty.drop": ("松开鼠标，添加这些文件", "Release to add these files"),
    "none.title": ("这个文件夹里没有文件", "No files in this folder"),
    "none.text": ("请选择其他文件夹，或直接选择文件。", "Choose another folder, or choose files."),
    "none.subfolders": (
        "文件都在里面的子文件夹中。",
        "The files are inside its subfolders.",
    ),
    "none.include": ("包含子文件夹", "Include subfolders"),
    "filtered.title": ("没有符合条件的文件", "No matching files"),
    "filtered.text": ("请修改筛选条件。", "Try a different filter."),
    "filtered.clear": ("显示全部文件", "Show all files"),
    "hidden.title": ("这里只有隐藏文件", "Only hidden files here"),
    "hidden.text": (
        "隐藏文件通常由系统或软件使用，一般不需要改名。",
        "Windows and apps use hidden files, so they rarely need renaming.",
    ),
    "failed.title": ("打不开这个位置", "This location can't be opened"),
    "cancelled.title": ("已停止读取", "Stopped reading"),
    "cancelled.text": ("没有改动任何文件。", "No files were changed."),
    "busy.scan": ("正在读取文件…", "Reading files…"),
    "busy.scan_count": (
        "正在读取文件…已找到 {n} 个",
        ("Reading files… 1 found", "Reading files… {n} found"),
    ),
    "busy.photos": ("正在读取拍摄时间…", "Reading photo dates…"),
    "busy.rename": ("正在改名…", "Renaming…"),
    "busy.undo": ("正在恢复名称…", "Restoring names…"),
    "busy.progress": ("{text} {done} / {total}", "{text} {done} of {total}"),
    "busy.stop": ("停止", "Stop"),
    # 底部
    "summary.total": ("共 {n} 个文件", ("1 file", "{n} files")),
    "summary.unchanged": ("{n} 个无变化", ("1 unchanged", "{n} unchanged")),
    "summary.excluded": ("{n} 个未勾选", ("1 not selected", "{n} not selected")),
    "summary.separator": ("，", ", "),
    "summary.problems": (
        "{n} 个有问题，会保留原名",
        ("1 problem, keeps its name", "{n} problems, keep their names"),
    ),
    "summary.only_problems": ("只看有问题的", "Show problems only"),
    "summary.number_clashes": ("重名自动加序号", "Number duplicates"),
    "summary.show_all": ("显示全部", "Show all"),
    "action.rename": ("改名 {n} 个文件", ("Rename 1 file", "Rename {n} files")),
    "action.rename_none": ("改名", "Rename"),
    "action.updating": ("正在更新…", "Updating…"),
    "action.continue": ("继续改名", "Rename more"),
    # 结果
    "result.renamed": (
        "已改名 {n} 个文件",
        ("Renamed 1 file", "Renamed {n} files"),
    ),
    "result.restored": (
        "已恢复 {n} 个文件的名称",
        ("Restored the name of 1 file", "Restored the names of {n} files"),
    ),
    "result.none_renamed": ("没有文件改名", "No files were renamed"),
    "result.none_restored": ("没有文件恢复名称", "No names were restored"),
    "result.counts": (
        "成功 {success} 个，跳过 {skipped} 个，失败 {failed} 个。",
        "{success} done, {skipped} skipped, {failed} failed.",
    ),
    "result.stopped": ("你中途停止了操作。", "You stopped partway through."),
    "result.reasons": (
        "没成功的文件保留原名，原因见“状态”一列。",
        "Files that weren't renamed kept their names. The Status column says why.",
    ),
    "result.recovery": (
        "有文件停在临时名称上，请关闭并重新打开本程序来恢复。",
        "Some files have a temporary name. Close and reopen this app to restore them.",
    ),
    "result.not_started": ("没有开始改名", "Renaming didn't start"),
    "result.history_failed": (
        "无法保存撤销记录，所以没有改动任何文件。{reason}",
        "The undo record couldn't be saved, so no files were changed. {reason}",
    ),
    "result.crashed": ("操作意外中断", "The operation was interrupted"),
    "result.crashed_text": (
        "部分文件可能已经改名。请重新打开本程序，它会检查并说明情况。技术信息：{reason}",
        "Some files may already be renamed. Reopen this app to check them. Details: {reason}",
    ),
    # 对话框
    "button.close": ("关闭", "Close"),
    "button.cancel": ("取消", "Cancel"),
    "button.ok": ("知道了", "OK"),
    "confirm.title": ("改名前请确认", "Check before renaming"),
    "confirm.text": (
        "要为 {n} 个文件改名吗？",
        ("Rename 1 file?", "Rename {n} files?"),
    ),
    "confirm.extension": (
        "{n} 个文件的扩展名会改变，可能无法直接双击打开。",
        (
            "The extension of 1 file will change, so it might not open with a double-click.",
            "The extensions of {n} files will change, so they might not open with a double-click.",
        ),
    ),
    "undo.title": ("撤销最近一次改名", "Undo the last rename"),
    "undo.heading": (
        "把 {n} 个文件恢复成原来的名称",
        ("Restore the original name of 1 file", "Restore the original names of {n} files"),
    ),
    "undo.when": ("改名时间：{time}", "Renamed on {time}"),
    "undo.blocked": (
        "{n} 个无法恢复，会保持现在的名称",
        (
            "1 can't be restored and keeps its name",
            "{n} can't be restored and keep their names",
        ),
    ),
    "undo.accept": ("恢复 {n} 个文件", ("Restore 1 file", "Restore {n} files")),
    "close.title": ("正在处理文件", "Still working"),
    "close.text": ("还没有处理完，要停止并关闭吗？", "Stop and close before it's finished?"),
    "close.detail": (
        "已经改好的文件会保持新名称，下次打开后可以撤销；其余文件保留原名。",
        "Files already renamed keep their new names, and you can undo that next time. "
        "The rest keep their names.",
    ),
    "close.accept": ("停止并关闭", "Stop and close"),
    "close.reject": ("继续处理", "Keep going"),
    # 上次中断
    "unfinished.title": ("上次的操作没有做完", "The last operation didn't finish"),
    "unfinished.counts": (
        "{time} 开始的操作：完成 {done} 个，还没处理 {rest} 个。文件内容没有受到影响。",
        "Started {time}: {done} done, {rest} not processed. File contents weren't affected.",
    ),
    "unfinished.stranded": (
        "{time} 的操作中断后，有 {n} 个文件停在临时名称上。文件内容没有受到影响。",
        (
            "The operation at {time} was interrupted and left 1 file with a temporary name. "
            "Its contents weren't affected.",
            "The operation at {time} was interrupted and left {n} files with temporary names. "
            "Their contents weren't affected.",
        ),
    ),
    "unfinished.review": ("查看并恢复…", "Review and restore…"),
    "unfinished.ask": ("恢复这些文件的原名吗？", "Restore the original names?"),
    "unfinished.steps": (
        "{steps}\n\n所在文件夹：{folder}",
        "{steps}\n\nFolder: {folder}",
    ),
    "unfinished.more": ("…共 {n} 步", "…{n} steps in total"),
    "unfinished.accept": ("恢复原名", "Restore names"),
    "unfinished.later": ("以后再说", "Not now"),
    "unfinished.done": ("已恢复原名", "Original names restored"),
    "unfinished.failed": ("有文件没能恢复", "Some files weren't restored"),
    "unfinished.failed_detail": (
        "可以关闭占用文件的程序，下次打开本程序时再试。"
        "如果你已经手动改好了名称，可以选择不再提醒（不会改动文件）。",
        "Close any app that uses the files, and try again next time you open this app. "
        "If you've already fixed the names yourself, you can stop these reminders. "
        "That doesn't change any files.",
    ),
    "unfinished.forget": ("不再提醒", "Stop reminding me"),
    "unfinished.retry": ("下次再试", "Try next time"),
    "unfinished.log_failed": ("无法更新撤销记录", "The undo record can't be updated"),
    # 其他
    "scan.problems": (
        "有 {n} 个位置打不开，已略过。例如：{where}（{why}）",
        (
            "1 location couldn't be opened and was skipped: {where} ({why})",
            "{n} locations couldn't be opened and were skipped. For example: {where} ({why})",
        ),
    ),
    "export.title": ("导出为 CSV", "Export as CSV"),
    "export.type": ("CSV 表格", "CSV table"),
    "export.preview_name": ("改名预览", "rename-preview"),
    "export.result_name": ("改名结果", "rename-results"),
    "export.done": ("已导出 {n} 行", ("Exported 1 row", "Exported {n} rows")),
    "export.reveal": ("打开所在文件夹", "Open folder"),
    "export.failed": ("导出失败", "Export failed"),
    "history.none": ("还没有撤销记录", "No undo history yet"),
    "history.none_text": ("第一次改名之后才会有记录。", "It's created the first time you rename."),
    "running.title": ("已经在运行", "Already running"),
    "running.text": (
        "批量文件改名预览器已经打开了。请切换到已打开的窗口。",
        "Batch Rename Previewer is already open. Switch to that window.",
    ),
    "about.text": (
        "批量文件改名预览器 {version}\n\n"
        "所有操作都在这台电脑上完成，不会上传文件名、路径或文件内容。\n\n"
        "本程序以 MIT 许可证开源；界面使用 Qt / PySide6（LGPLv3）。",
        "Batch Rename Previewer {version}\n\n"
        "Everything happens on this computer. File names, paths, and contents are never "
        "uploaded.\n\n"
        "Open source under the MIT License. The interface uses Qt / PySide6 (LGPLv3).",
    ),
}

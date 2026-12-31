import os
import time
from datetime import datetime

import pytest

from conftest import contents, make, plan_for
from rename_previewer.core.planner import Status, build_plan, location_warning
from rename_previewer.core.rules import (
    AddDate,
    AddNumber,
    AddText,
    CaseStyle,
    ChangeCase,
    DateSource,
    Position,
    RemoveBrackets,
    RemoveChars,
    ReplaceText,
    Scope,
)
from rename_previewer.core.scanner import FileEntry, scan


def statuses(plan):
    return {item.old_name: item.status for item in plan.items}


def new_names(plan):
    return {item.old_name: item.new_name for item in plan.ready}


def test_preview_never_touches_files(folder):
    make(folder, "a.txt", "b.txt")
    before = contents(folder)
    plan = plan_for(folder, AddText(text="x"), AddNumber())
    assert len(plan.ready) == 2
    assert contents(folder) == before


def test_no_rules_means_unchanged(folder):
    make(folder, "a.txt")
    assert statuses(plan_for(folder)) == {"a.txt": Status.UNCHANGED}


def test_empty_name_is_blocked_even_with_extension(folder):
    make(folder, "ab.jpg", "abcd.jpg")
    for rule in (RemoveChars(count=2), RemoveChars(count=2, scope=Scope.FULL)):
        plan = plan_for(folder, rule)
        assert statuses(plan) == {"ab.jpg": Status.BLOCKED, "abcd.jpg": Status.READY}
        assert "空" in str(plan.items[0].message)


def test_invalid_characters_are_blocked(folder):
    make(folder, "a.txt")
    [item] = plan_for(folder, AddText(text="1:2/")).items
    assert item.status == Status.BLOCKED
    assert ": /" in str(item.message)


def test_duplicates_in_batch_are_all_blocked(folder):
    make(folder, "a1.txt", "b1.txt", "c22.txt")
    plan = plan_for(folder, RemoveChars(count=1))
    assert statuses(plan) == {
        "a1.txt": Status.BLOCKED,
        "b1.txt": Status.BLOCKED,
        "c22.txt": Status.READY,
    }


def test_same_name_in_different_folders_is_fine(folder):
    make(folder, "x/a1.txt", "y/b1.txt")
    assert len(plan_for(folder, RemoveChars(count=1), recursive=True).ready) == 2


def test_duplicates_differing_only_in_case(folder):
    make(folder, "1a.txt", "2A.txt")
    plan = plan_for(folder, RemoveChars(count=1))
    assert plan.count(Status.BLOCKED) == 2
    assert "大小写" in str(plan.items[0].message)


def test_conflict_with_file_folder_or_unlisted_name(folder):
    make(folder, "a.txt", "b.txt", "子文件夹/x.txt")
    plan = plan_for(folder, ReplaceText(find="a.txt", replacement="B.TXT", scope=Scope.FULL))
    assert statuses(plan)["a.txt"] == Status.BLOCKED
    assert "大小写" in str(plan.items[0].message)
    plan = plan_for(folder, ReplaceText(find="a.txt", replacement="子文件夹", scope=Scope.FULL))
    assert statuses(plan)["a.txt"] == Status.BLOCKED


def test_case_only_rename_of_one_file_is_allowed(folder):
    make(folder, "Photo.TXT")
    plan = plan_for(folder, ChangeCase(style=CaseStyle.LOWER))
    assert new_names(plan) == {"Photo.TXT": "photo.TXT"}


def test_swap_and_shift_are_allowed(folder):
    make(folder, "a.txt", "ab.txt", "abb.txt")
    plan = plan_for(folder, AddText(text="b", position=Position.END))
    assert len(plan.ready) == 3


def test_blocked_file_blocks_those_who_need_its_name(folder):
    # c 不改名（取消勾选），于是 bc→c 被挡，abc→bc 也被挡
    make(folder, "abc.txt", "bc.txt", "c.txt")
    plan = plan_for(folder, RemoveChars(count=1), excluded={(str(folder), "c.txt")})
    assert statuses(plan) == {
        "abc.txt": Status.BLOCKED,
        "bc.txt": Status.BLOCKED,
        "c.txt": Status.EXCLUDED,
    }


def test_long_blocking_chain_is_fast(folder):
    from rename_previewer.core.planner import Move, find_conflicts

    size = 20_000
    names = {f"{i}" for i in range(size + 1)}
    moves = {i: Move("d", f"{i}", f"{i + 1}") for i in range(size)}
    assert len(find_conflicts(moves, {"d": names})) == size
    assert find_conflicts(moves, {"d": names - {f"{size}"}}) == {}


def test_excluded_files_do_not_consume_numbers(folder):
    make(folder, "a.txt", "b.txt", "c.txt")
    plan = plan_for(folder, AddNumber(digits=1), excluded={(str(folder), "b.txt")})
    assert new_names(plan) == {"a.txt": "1_a.txt", "c.txt": "2_c.txt"}


def test_number_restart_per_folder(folder):
    make(folder, "x/a.txt", "x/b.txt", "y/c.txt")
    rule = AddNumber(digits=1, restart_per_folder=True)
    plan = plan_for(folder, rule, recursive=True)
    assert new_names(plan) == {"a.txt": "1_a.txt", "b.txt": "2_b.txt", "c.txt": "1_c.txt"}


def test_extension_change_is_flagged(folder):
    make(folder, "a.txt")
    rule = ReplaceText(find="txt", replacement="md", scope=Scope.EXTENSION)
    [item] = plan_for(folder, rule).items
    assert item.status == Status.READY
    assert item.extension_changed
    [item] = plan_for(folder, ChangeCase(style=CaseStyle.UPPER, scope=Scope.FULL)).items
    assert not item.extension_changed


def test_too_long_path_is_blocked(folder):
    make(folder, "a.txt")
    [item] = plan_for(folder, AddText(text="长" * 230)).items
    assert item.status == Status.BLOCKED
    assert "路径" in str(item.message)


def test_strange_modified_time_blocks_only_that_file(folder):
    from rename_previewer.core.planner import build_plan
    from rename_previewer.core.scanner import FileEntry

    entries = [FileEntry("d", "a", None), FileEntry("d", "b", 1e18), FileEntry("d", "c", 1e9)]
    plan = build_plan(entries, [AddDate()], {"d": {"a", "b", "c"}})
    assert [i.status for i in plan.items] == [Status.BLOCKED, Status.BLOCKED, Status.READY]


@pytest.mark.skipif(os.name != "nt", reason="仅 Windows")
def test_location_warning(folder):
    assert location_warning(r"C:\Windows\System32")
    assert location_warning("C:\\")
    assert location_warning(str(folder)) is None
    assert location_warning(r"C:\WindowsPhotos") is None


def test_scan_occupied_includes_hidden_conflicts(folder):
    make(folder, "a.txt", "desktop.ini")
    assert "desktop.ini" in scan([str(folder)]).occupied[str(folder)]


# ---- 手动修改与自动序号 ----


def key(folder, name):
    return str(folder), name


def test_manual_name_wins_and_numbers_do_not_shift(folder):
    make(folder, "a.txt", "b.txt", "c.txt")
    plan = plan_for(folder, AddNumber(), manual={key(folder, "b.txt"): "封面.txt"})
    assert new_names(plan) == {"a.txt": "001_a.txt", "b.txt": "封面.txt", "c.txt": "003_c.txt"}
    assert [item.manual for item in plan.items] == [False, True, False]


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("a.txt", Status.UNCHANGED),
        ("x?.txt", Status.BLOCKED),
        ("../x.txt", Status.BLOCKED),
        (".txt", Status.BLOCKED),
        ("CON.txt", Status.BLOCKED),
        ("B.TXT", Status.BLOCKED),
        ("A.txt", Status.READY),
        ("x.md", Status.READY),
    ],
)
def test_manual_names_get_the_same_checks(folder, name, status):
    make(folder, "a.txt", "b.txt")
    plan = plan_for(folder, manual={key(folder, "a.txt"): name})
    assert statuses(plan) == {"a.txt": status, "b.txt": Status.UNCHANGED}
    assert plan.items[0].extension_changed == (name == "x.md")


def test_clashes_are_numbered_on_request(folder):
    make(folder, "图 (1).jpg", "图 (2).jpg", "图 (3).jpg", "图 (3).png")
    plan = plan_for(folder, RemoveBrackets())
    assert plan.clashes == 3 and len(plan.ready) == 1
    plan = plan_for(folder, RemoveBrackets(), number_clashes=True)
    assert [item.new_name for item in plan.items] == [
        "图.jpg",
        "图 (2).jpg",
        "图 (3).jpg",
        "图.png",
    ]
    assert plan.clashes == 0 and plan.count(Status.UNCHANGED) == 2


def test_numbering_avoids_existing_and_wanted_names(folder):
    make(folder, "1x", "2x", "3x", "4x (2)", "x (3)", "X")
    found = scan([str(folder)])
    entries = [e for e in found.entries if e.name not in ("x (3)", "X")]
    plan = build_plan(entries, [RemoveChars()], found.occupied, number_clashes=True)
    # “x”和“x (3)”已被别的文件占用，“x (2)”是另一个文件本来就要用的名称
    assert new_names(plan) == {"1x": "x (4)", "2x": "x (5)", "3x": "x (6)", "4x (2)": "x (2)"}


def test_manual_name_keeps_its_place_when_numbering(folder):
    make(folder, "1x", "2x")
    plan = plan_for(folder, RemoveChars(), manual={key(folder, "2x"): "x"}, number_clashes=True)
    assert new_names(plan) == {"1x": "x (2)", "2x": "x"}


def test_numbering_many_clashes_is_fast(folder):
    entries = [FileEntry(str(folder), f"{i:05}x", 0.0) for i in range(10_000)]
    occupied = {str(folder): {e.name for e in entries}}
    start = time.perf_counter()
    plan = build_plan(entries, [RemoveChars(count=5)], occupied, number_clashes=True)
    assert time.perf_counter() - start < 5
    assert len({item.new_name for item in plan.ready}) == 10_000


def test_date_taken_missing_is_explained(folder):
    make(folder, "a.jpg", "b.jpg")
    taken = {key(folder, "a.jpg"): datetime(2024, 5, 1), key(folder, "b.jpg"): None}
    plan = plan_for(folder, AddDate(source=DateSource.TAKEN), taken=taken)
    assert new_names(plan) == {"a.jpg": "2024-05-01_a.jpg"}
    assert "没有拍摄时间" in str(plan.items[1].message)

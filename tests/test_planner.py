import os

import pytest

from conftest import contents, make, plan_for
from rename_previewer.core.planner import Status, location_warning
from rename_previewer.core.rules import (
    AddDate,
    AddNumber,
    AddText,
    CaseStyle,
    ChangeCase,
    Position,
    RemoveChars,
    ReplaceText,
    Scope,
)
from rename_previewer.core.scanner import scan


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

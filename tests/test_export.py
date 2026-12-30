import csv

from rename_previewer.core.export import write_csv


def test_csv_round_trip(tmp_path):
    path = tmp_path / "结果.csv"
    row = ('旧,名 "1".txt', "新名.txt", r"C:\照片", "将改名", "")
    write_csv(str(path), [row, ("=1+1.txt", "-a", "x", "y", "z")])
    assert path.read_bytes().startswith(b"\xef\xbb\xbf")
    with open(path, encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.reader(stream))
    assert rows[0] == ["原文件名", "新文件名", "所在文件夹", "状态", "说明"]
    assert rows[1] == list(row)
    assert rows[2][:2] == ["'=1+1.txt", "'-a"]


def test_csv_with_unpaired_surrogate(tmp_path):
    path = tmp_path / "x.csv"
    write_csv(str(path), [("坏\ud800名",)])
    assert r"\ud800" in path.read_text(encoding="utf-8-sig")

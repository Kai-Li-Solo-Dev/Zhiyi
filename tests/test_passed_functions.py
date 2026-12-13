"""已有的函式的檢查。跑法：cd ~/harness/tools/judge1 && ~/harness/.venv/bin/python -m pytest -q test_已有的函式.py"""
import json

from zhiyi.pipeline import passed_functions as H   # noqa: E402

PROMPT_A = 'task = {\n    "def": \'make_a\',\n    "gets": \'x: int\',\n    "returns": \'an int\',\n    "example": \'1 -> 2\',\n}\n\n# job: write the function in task.\n'


def stage(out, run, name, code, state="全過"):
    """在假的外面放一場：程式、送出去的 prompt、總表。"""
    folder = out / "stages" / run
    folder.mkdir(parents=True)
    (folder / "寫_code.py").write_text(code, encoding="utf-8")
    (folder / "寫_prompt.txt").write_text(PROMPT_A.replace("make_a", name), encoding="utf-8")
    board = out / "stages" / run.rsplit("-", 1)[0]
    board.mkdir(parents=True, exist_ok=True)
    (board / "寫_chain.json").write_text(json.dumps({"def": [{"標籤": run, "狀態": state}]}, ensure_ascii=False), encoding="utf-8")


def py_folder(tmp_path, monkeypatch, rows):
    out = tmp_path / "外面"
    monkeypatch.setattr(H.data_dir, "where", lambda: out)
    folder = tmp_path / "judge1.0" / "一支py"
    folder.mkdir(parents=True)
    (folder / "場.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return out, folder


def test_nothing_ready_does_nothing(tmp_path, monkeypatch):
    out, folder = py_folder(tmp_path, monkeypatch, [])
    (folder / "p.txt").write_text("task = {}\n", encoding="utf-8")
    assert H.prepare(folder, "make_b", folder / "p.txt") == (None, None)
    assert not (folder / "送出的").exists()


def test_gives_passed_functions_the_prompt_names(tmp_path, monkeypatch):
    """prompt 提到名字、最後一場全過的函式：程式放進前面的檔，prompt 接上那一段（放在 # job: 前面），agent 的檔不變。"""
    out, folder = py_folder(tmp_path, monkeypatch, [{"函式": "make_a", "場": "t-a-1"}, {"函式": "make_c", "場": "t-c-1"}])
    stage(out, "t-a-1", "make_a", "def make_a(x):\n    return x + 1\n")
    stage(out, "t-c-1", "make_c", "def make_c(x):\n    return x\n")
    mine = 'task = {\n    "def": \'make_b\',\n}\n\nmust_do = ["use make_a on x"]\n\n# job: write the function in task.\n'
    (folder / "p.txt").write_text(mine, encoding="utf-8")
    front, sent = H.prepare(folder, "make_b", folder / "p.txt")
    assert front.read_text(encoding="utf-8") == "def make_a(x):\n    return x + 1\n"   # make_c 的名字 prompt 沒提到，不給
    text = sent.read_text(encoding="utf-8")
    assert H.HEAD in text and "#   make_a(x): gets x: int; returns an int" in text and "#     e.g. 1 -> 2" in text
    assert "make_c" not in text
    assert text.index(H.HEAD) < text.index("# job:")
    assert (folder / "p.txt").read_text(encoding="utf-8") == mine


def test_function_that_did_not_pass_is_not_given(tmp_path, monkeypatch):
    out, folder = py_folder(tmp_path, monkeypatch, [{"函式": "make_a", "場": "t-a-1"}])
    stage(out, "t-a-1", "make_a", "def make_a(x):\n    return x\n", state="沒過")
    (folder / "p.txt").write_text("task = {}\nuse make_a\n", encoding="utf-8")
    assert H.prepare(folder, "make_b", folder / "p.txt") == (None, None)


def test_the_function_being_sent_and_older_runs_are_left_out(tmp_path, monkeypatch):
    """要送的那個函式自己不放；同一個函式送過兩次，用最後一次。"""
    out, folder = py_folder(tmp_path, monkeypatch, [{"函式": "make_a", "場": "t-a-1"}, {"函式": "make_b", "場": "t-b-1"}, {"函式": "make_a", "場": "t-a2-1"}])
    stage(out, "t-a-1", "make_a", "def make_a(x):\n    return 'old'\n")
    stage(out, "t-a2-1", "make_a", "def make_a(x):\n    return 'new'\n")
    stage(out, "t-b-1", "make_b", "def make_b(x):\n    return x\n")
    (folder / "p.txt").write_text("task = {}\nuse make_a and make_b\n", encoding="utf-8")
    front, _ = H.prepare(folder, "make_b", folder / "p.txt")
    assert front.read_text(encoding="utf-8") == "def make_a(x):\n    return 'new'\n"

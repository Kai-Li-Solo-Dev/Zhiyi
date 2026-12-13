"""考的檢查（會真的開工作箱跑，每個約一秒）。跑法：cd ~/harness/tools/judge1 && ~/harness/.venv/bin/python -m pytest -q test_考.py"""
import json
import shutil
import subprocess
import sys

import pytest

from zhiyi.pipeline import exam as K   # noqa: E402


def _bwrap_available() -> bool:
    if not sys.platform.startswith("linux") or not shutil.which("bwrap"):
        return False
    try:
        r = subprocess.run(
            ["bwrap", "--unshare-all", "--ro-bind", "/", "/", "true"],
            capture_output=True, timeout=5,
        )
        return r.returncode == 0
    except Exception:
        return False


_BWRAP_OK = _bwrap_available()
_NEEDS_BWRAP = pytest.mark.skipif(not _BWRAP_OK, reason="bwrap --unshare-all unavailable in this environment")

ASK = 'def ask(send, messages):\n    reply = send(messages, [])\n    if "error" in reply:\n        raise ValueError(reply["error"])\n    return reply["message"]["content"]\n'
FAKES = ('def fake_send(messages, tools):\n    return {"message": {"content": "got " + str(len(messages))}}\n\n'
         'def broken_send(messages, tools):\n    return {"error": "cannot reach the server"}\n')


def cases_file(tmp_path, rows, name="ask"):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps({"函式": name, "題": rows}, ensure_ascii=False), encoding="utf-8")
    return path


@_NEEDS_BWRAP
def test_fake_outside_thing_is_handed_to_the_function(tmp_path):
    """參數裡的 {"$假的": 名字} 換成假的東西；要丟錯的題照錯的種類和訊息比；寫錯的預期判成不對。"""
    rows = [{"名字": "有回", "參數": [{"$假的": "fake_send"}, [{"role": "user", "content": "hi"}]], "預期": "got 1"},
            {"名字": "連不上要停", "參數": [{"$假的": "broken_send"}, []], "預期": {"丟出": "ValueError", "訊息": "cannot reach the server"}},
            {"名字": "預期寫錯", "參數": [{"$假的": "fake_send"}, []], "預期": "got 9"}]
    result = K.check(ASK, cases_file(tmp_path, rows), fakes=FAKES)
    assert [r["對"] for r in result["題"]] == [True, True, False] and result["過了"] == 2 and result["題數"] == 3


@_NEEDS_BWRAP
def test_front_code_and_old_single_input_cases(tmp_path):
    """已有的函式放在前面叫得到；舊寫法「輸入」（整個給最後一個參數）照樣考。"""
    rows = [{"名字": "一", "輸入": 2, "預期": 5}]
    result = K.check("def twice_plus_one(x):\n    return double(x) + 1\n", cases_file(tmp_path, rows, "twice_plus_one"), front="def double(x):\n    return x * 2\n")
    assert result["過了"] == 1


def test_program_that_cannot_load_fails_every_case(tmp_path):
    result = K.check("def ask(:\n", cases_file(tmp_path, [{"名字": "一", "參數": [], "預期": 1}]))
    assert result["過了"] == 0 and "載入" in result


@_NEEDS_BWRAP
def test_files_before_and_after(tmp_path):
    """先有的檔叫函式以前就在；跑完的檔要在、字要一樣；每一題各自一個空資料夾。"""
    code = 'def note(path, word):\n    old = open(path).read() if __import__("os").path.exists(path) else ""\n    open(path, "w").write(old + word)\n'
    rows = [{"名字": "接在後面", "參數": ["a.txt", "b"], "預期": None, "先有的檔": {"a.txt": "a"}, "跑完的檔": {"a.txt": "ab"}},
            {"名字": "上一題的檔這一題看不到", "參數": ["a.txt", "b"], "預期": None, "跑完的檔": {"a.txt": "b"}},
            {"名字": "檔的字不對", "參數": ["a.txt", "b"], "預期": None, "跑完的檔": {"a.txt": "x"}}]
    result = K.check(code, cases_file(tmp_path, rows, "note"))
    assert [r["對"] for r in result["題"]] == [True, True, False]


def test_each_row_carries_its_arguments_and_expected(tmp_path):
    """每一題交回的那一包帶假例子檔寫的參數和預期（對的、不對的、丟錯的、程式載不進來的都帶）。"""
    rows = [{"名字": "不對", "參數": [{"$假的": "fake_send"}, []], "預期": "got 9"},
            {"名字": "丟錯", "參數": [{"$假的": "broken_send"}, []], "預期": "x"}]
    result = K.check(ASK, cases_file(tmp_path, rows), fakes=FAKES)
    assert [(r["參數"], r["預期"]) for r in result["題"]] == [(r["參數"], r["預期"]) for r in rows]
    broken = K.check("def ask(:\n", cases_file(tmp_path, rows))
    assert [(r["參數"], r["預期"]) for r in broken["題"]] == [(r["參數"], r["預期"]) for r in rows]


def test_check_text_follows_lang(monkeypatch):
    """寫_check.txt：zh-TW keeps the wording word for word; en says the same facts in English.
    The result itself (what 場.jsonl / 寫_check.json record) is not changed by the language."""
    from zhiyi.pipeline import exam as E
    result = {"過了": 1, "題數": 3, "載入": "rustc 編不過：\nerror[E0308]: mismatched types",
              "題": [{"名字": "ok", "對": True, "給了": "1"},
                     {"名字": "neg", "對": False, "給了": "（程式編不過）"},
                     {"名字": "big", "對": False, "給了": "（跑到這一題以前程式就停了，結束碼 101）"}]}
    monkeypatch.setenv("ZHIYI_LANG", "zh-TW")
    assert E.check_text("cases_f.json", result) == (
        "假例子檔 cases_f.json｜假例子 1 對 2 不對\n"
        "  - 程式載不進來｜rustc 編不過：\nerror[E0308]: mismatched types｜不對\n"
        "  - neg｜實際：（程式編不過）｜不對\n"
        "  - big｜實際：（跑到這一題以前程式就停了，結束碼 101）｜不對\n")
    monkeypatch.setenv("ZHIYI_LANG", "en")
    assert E.check_text("cases_f.json", result) == (
        "Cases file cases_f.json | cases: 1 passed, 2 failed\n"
        "  - the program could not be loaded | rustc could not compile it:\nerror[E0308]: mismatched types | FAIL\n"
        "  - neg | actual: (the program did not compile) | FAIL\n"
        "  - big | actual: (the program stopped before this case, exit code 101) | FAIL\n")
    assert result["題"][1]["給了"] == "（程式編不過）"

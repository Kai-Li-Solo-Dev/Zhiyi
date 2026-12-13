"""plan_check（11/18 做完：五個 def 都是 Bolt 寫、kai 挑過的；格式檔 實驗/py/plan_check/格式.txt）

做什麼：照計畫目錄（實驗/方法庫/計畫目錄.json）每個計畫「看得到的樣子」，查一個函式照不照計畫。
  what_is_in（B1）：一個 def 叫了哪些名字、有哪幾種 if／for／while／raise／break、幾個 return。
  shows（B5）：what_is_in 的結果有沒有照一個計畫的樣子。
  followed（B6）：哪些計畫沒照、哪些沒查（不在目錄或沒有樣子）；只看程式裡的字（語法樹），不懂意思（11/22 起不再認格名、不 raise）。
  tell（B2）：給 Bolt 的那幾行，系統檢查全過了才說（kai 11/17 選 B：先把答案弄對，再提醒形狀）；沒查的不說，樣子照 SHAPE_WORDS 的順序寫成英文（11/18）。
  conflicts（B3）：送出前，拿每個計畫自己的每個範例跑 followed；有一個不照＝計畫跟檢查打架，不送。
  load_catalog：讀計畫目錄、照名字排成 {名字: 計畫}；Opus 寫的共用讀檔（CONCEPT 4：Opus 已經寫出來的不交 Bolt），stage_run 和 做一個def.py 都叫它，不在格式檔。
原意：kai 11/17「to make it a common PY that help you every time. So we don't waste our experience on learning the patterns of our local AI」
  （實驗/py/plan_check/原文.txt）；從 stage_run 拆出來的五支之一。
不做什麼：除了 load_catalog 讀計畫目錄，不讀檔、不寫檔（11/18 起不再記 計畫沒照.jsonl）；不收集程式長相的習慣（那是另一件，草稿「收集本機 AI 程式長相的習慣」）；
  用沒作用的寫法湊過樣子這種查不到（A7：系統的限制，交給報告、System One、kai）。
誰用：stage_run（送出前 conflicts、跑的時候和跑完 followed、tell）；做一個def.py 第 16 關（conflicts）。
"""
import ast
import json

SHAPE_WORDS = [["叫全部", "calls {}"], ["叫其中一個", "calls one of {}"], ["有", "has {}"], ["沒有", "has no {}"], ["至少幾個 return", "has at least {} returns"]]   # tell 照這個順序把樣子寫成英文（11/18 kai Y：固定的字是資料；順序放在資料裡）


def load_catalog(path):
    """計畫目錄讀成 {名字: 計畫}；沒有這個檔回空的。"""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    out = {}
    for plan in data["計畫"]:
        out[plan["名字"]] = plan
    return out


# what_is_in：Bolt 寫的 wi4-a，Opus 小修（11/18 kai Y：叫的名字那段跟外面的 if／elif 並排、set、kind.lower()、拿掉 Counter；格式檔 C1，拿程式字）
def what_is_in(code):
    tree = ast.parse(code)
    calls = set()
    has = set()
    returns = 0
    for node in ast.walk(tree):
        kind = type(node).__name__
        if kind == "Call" and isinstance(node.func, ast.Name):
            calls.add(node.func.id)
        elif kind == "Call" and isinstance(node.func, ast.Attribute):
            calls.add(node.func.attr)
        elif kind in ("If", "For", "While", "Raise", "Break"):
            has.add(kind.lower())
        elif kind == "Return":
            returns += 1
    return {"calls": sorted(calls), "has": sorted(has), "returns": returns}


# shows：Bolt 寫的 sh1-a（11/18 kai Y；拿掉註解.py 拿掉註解，Opus 小修：前三行 found.get(…, 預設) 改成直接取值——found 是 what_is_in 交的，三格一定在）
def shows(found, shape):
    calls = found["calls"]
    has = found["has"]
    returns = found["returns"]

    if not all(name in calls for name in shape.get("叫全部", [])):
        return False

    one = shape.get("叫其中一個", [])
    if one and not any(name in calls for name in one):
        return False

    if not all(word in has for word in shape.get("有", [])):
        return False

    if any(word in has for word in shape.get("沒有", [])):
        return False

    if returns < shape.get("至少幾個 return", 0):
        return False

    return True


# followed：Bolt 寫的 fo2-a 原樣（11/18 kai Y；格式檔 C3，拿程式字；計畫目錄同一天拿掉空的「看得到的樣子」，沒有樣子只剩一種寫法）；11/22 kai「We don't need raise」：拿掉認格名和 raise，不認得的格照 shows 查，查不過就進沒照
def followed(code, plans, catalog):
    found = what_is_in(code)
    not_followed = []
    not_checked = []
    for plan in plans:
        plan_def = catalog.get(plan)
        if plan_def is None:
            not_checked.append(plan)
            continue
        shape = plan_def.get("看得到的樣子")
        if shape is None:
            not_checked.append(plan)
            continue
        if not shows(found, shape):
            not_followed.append(plan)
    return {"not_followed": not_followed, "not_checked": not_checked}


# tell：Bolt 寫的 pc3-bolt-b-2（te3，11/18 kai Y；Opus 拿掉函式裡又抄一次的 SHAPE_WORDS，用檔案上面那個；格式檔 C4：沒查的不說、照 SHAPE_WORDS 的順序）
def tell(result, plans, passed, catalog):
    if not passed:
        return ""
    lines = []
    not_followed = set(result.get("not_followed", []))
    not_checked = set(result.get("not_checked", []))
    for plan in plans:
        if plan in not_checked:
            continue
        followed = plan not in not_followed
        shape = catalog[plan]["看得到的樣子"]
        parts = []
        for key, words in SHAPE_WORDS:
            if key in shape:
                value = shape[key]
                if key == "至少幾個 return":
                    text = words.format(str(value))
                else:
                    text = words.format(", ".join(value))
                parts.append(text)
        line = "plan check: " + plan + (" followed" if followed else " not followed")
        line += " (the plan's shape: " + "; ".join(parts) + ")"
        lines.append(line)
    return "\n".join(lines)


# conflicts：Bolt 寫的 pc3-bolt-b-3（cf2，11/18 kai Y；格式檔 C5：計畫目錄只有新格式 examples，每個範例都查、一個計畫只列一次）
def conflicts(plans, catalog):
    result = []
    for plan in plans:
        plan_entry = catalog.get(plan)
        if plan_entry is None:
            continue
        shape = plan_entry.get("看得到的樣子")
        if shape is None:
            continue
        examples = plan_entry.get("examples", [])
        conflicted = False
        for example in examples:
            code = example.get("code")
            check = followed(code, [plan], catalog)
            if check["not_followed"]:
                conflicted = True
                break
        if conflicted:
            result.append(plan + "：計畫自己的範例，照計畫的程式查不過（看得到的樣子 " + str(shape) + "）")
    return result

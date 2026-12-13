from typing import Any


def make_problem(file, case, name, reason, detail):
    return {"file": file, "case": case, "name": name, "reason": reason, "detail": detail}


def missing_keys(item: dict) -> list[str]:
    REQUIRED = ("名字", "參數", "預期")
    return [k for k in REQUIRED if k not in item]


def case_problem(file, number, item):
    if not isinstance(item, dict):
        return make_problem(file, number, None, "case_not_object", "")
    name = item.get("名字")
    missing = missing_keys(item)
    if missing:
        return make_problem(file, number, name, "case_missing_keys", ", ".join(missing))
    if not isinstance(item["參數"], list):
        return make_problem(file, number, name, "args_not_list", "")
    return None


def list_problems(file, cases):
    problems = []
    if len(cases) < 2:
        problems.append(make_problem(file, None, None, "too_few_cases", str(len(cases))))
    for number, item in enumerate(cases, start=1):
        result = case_problem(file, number, item)
        if result is not None:
            problems.append(result)
    return problems


def data_problems(name, file, data):
    if not isinstance(data, dict):
        return [make_problem(file, None, None, "not_object", "")]
    problems = []
    if data.get("函式") != name:
        problems.append(make_problem(file, None, None, "wrong_function_name", repr(data.get("函式"))))
    cases = data.get("題")
    if not isinstance(cases, list):
        problems.append(make_problem(file, None, None, "cases_not_list", ""))
        return problems
    return problems + list_problems(file, cases)


def file_problems(name, entry):
    file = "cases_" + name + ".json"
    entry = entry or {}
    status = entry.get("status")
    if status == "bad_json":
        return [make_problem(file, None, None, "bad_json", str(entry.get("error", "")))]
    if status == "ok":
        return data_problems(name, file, entry.get("data"))
    return [make_problem(file, None, None, "missing_file", "")]


def case_file_problems(fn_names, case_files):
    problems = []
    for name in fn_names:
        problems.extend(file_problems(name, case_files.get(name)))
    return problems


def runner_problems(file, result, marker):
    if "載入" in result:
        return [make_problem(file, None, None, "load_failed", str(result["載入"]))]
    problems = []
    for number, row in enumerate(result.get("題", []), start=1):
        given = str(row.get("給了", ""))
        if marker not in given:
            problems.append(make_problem(file, number, row.get("名字"), "did_not_reach_stub", given))
    return problems

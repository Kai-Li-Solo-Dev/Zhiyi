"""考：拿假例子考一個函式，在工作箱裡跑；假例子可以交一個「假的外面的東西」給函式。（kai 11/24 Y）

做什麼：給函式的程式、假例子檔，（有的話）放在前面的程式、假的東西的檔。
  在工作箱（judge 的 入口.execute_bash：沒有網路、看不到家目錄、只寫得到那個資料夾）裡一題一題叫函式，交回每一題對不對、函式實際交出什麼。
  假例子檔的樣子照舊：{"函式", "題": [{"名字", "參數": [...], "預期": 值}]}。兩樣新的：
    參數裡寫 {"$假的": "名字"}：考的時候換成「假的東西的檔」裡叫那個名字的東西（例：一個假的「問模型」函式）。
    預期寫 {"丟出": "KeyError"}：函式要丟出那一種錯才算對；可以再加 "訊息": "..." 連字一起比。
    一題可以寫 "先有的檔": {路徑: 字}（叫函式以前先放好的檔）、"跑完的檔": {路徑: 字}（叫完以後這個檔要在、字要一樣）。
    每一題在自己的空資料夾裡跑，路徑寫相對的（例 "f.py"、"runs/a/rounds.jsonl"）；函式交出「沒有」的，預期寫 null。
原意：run_function 這種 py 有函式要問模型伺服器、要在工作箱下指令。kai 11/23 同意把這些做成從外面傳進來的函式；
  舊的考法（跑假例子.py）的假例子只放得了值，而且「環境」是每支 py 手抄一段的表。這支不靠那張表：要用的東西都由假例子自己交進去。
不做什麼：不判斷為什麼錯；不改任何檔（只在工作箱裡寫暫存的）；不連網路。
誰用：builder_direct.py（Builder 寫完函式以後）、kp_* 關卡與 server.py。
  每一題交回的那一包也帶「參數」「預期」（假例子檔寫的原樣）：拿結果的人不用回頭讀假例子檔，一題的事實自己就完整（kai 11/24 Y）。
Rust（11/25 kai：引擎大部分用 Rust；這支 py 的資料夾 模式.txt 寫「語言：rust」就走這條）：
  假例子檔同一個樣子，但「參數」的每一個和「預期」都是一段 Rust 的寫法（字），例 "參數": ["&[5u8, 0, 0, 0]", "4"]、"預期": "Ok(Value::U32(5))"。
  系統排成一個 .rs：資料夾的 型別.rs（use 和共用的型別）→ 放在前面的函式 → 這個函式 → 每一題一段（叫函式、用 == 跟預期比、用 {:?} 印它交出的）。
  在工作箱裡用 rustc 單檔編（不開最佳化：整數爆掉、讀超出範圍會當場停），再跑。編不過：每一題都算不對，「載入」是編譯器說的話。
  一題跑到一半停掉（panic）：那一題不對，「給了」是它停的時候說的話。編得過但有警告：結果多一格「警告」。
C（11/29 kai：Rust 留安全的部分，要硬體能力的小部分——寬指令、對映檔、一直開著的核心——用 C；模式.txt 寫「語言：c」就走這條）：
  假例子檔同一個樣子，「參數」每一個、「預期」都是一段 C 的寫法（字）；一題可以多兩格：
    "準備"：叫函式以前先跑的幾行 C（例：宣告陣列），"看"：叫完以後拿來比的 C 式子（一個或一串；函式把答案寫進陣列的時候用，「預期」也寫成一樣多個）。
  系統排成一個 .c：這一支的 型別.h → 放在前面的函式 → 這個函式 → main（第 k 題在 ./main k 才跑，每一題自己一個行程，一題當掉不影響別題）。
  在工作箱裡用 gcc 編（-O1 -mavx2 -mfma，開 UBSan：整數爆掉、位移錯、大小寫死的陣列讀到外面會當場停）。工作箱的記憶體上限讓 AddressSanitizer 跑不起來（11/29 試過），
  所以交給函式的陣列用 JUDGE1_ARRAY／JUDGE1_ZEROS 做：陣列放在一頁的尾端、下一頁不准碰，多讀多寫一格就當場停。
  比法：整數、小數用 ==；有「差多少以內」就比差多少以內（NaN 對 NaN 算對）。
用法：python3 -m zhiyi.pipeline.exam <程式檔> <假例子檔> [--前面=<py 檔>] [--假的=<py 檔>]      印一份 JSON：{"過了", "題數", "題": [{"名字", "對", "給了", "參數", "預期"}]}
"""
import json
import re
import sys
import time
from pathlib import Path

from zhiyi.config import get_lang, msg   # noqa: E402
from zhiyi.sandbox import agent_entry   # noqa: E402
from zhiyi.pipeline import c_case_program, go_case_program, property_core, ts_typecheck_program   # noqa: E402  built with Zhiyi (#30)

INNER = r'''
import json, sys
job = json.load(open("job.json", encoding="utf-8"))
ns = {}
try:
    exec(compile(job["fakes"], "fakes", "exec"), ns)
    exec(compile(job["front"], "front", "exec"), ns)
    exec(compile(job["code"], "your code", "exec"), ns)
    func = ns[job["func"]]
except Exception as e:
    json.dump({"load": type(e).__name__ + ": " + str(e)}, open("result.json", "w", encoding="utf-8"), ensure_ascii=False)
    sys.exit()


def real(x):
    """參數裡的 {"$假的": 名字} 換成假的東西的檔裡那個名字的東西；其他照原樣，一層一層往裡換。"""
    if isinstance(x, dict):
        if list(x.keys()) == ["$假的"]:
            return ns[x["$假的"]]
        return {k: real(v) for k, v in x.items()}
    if isinstance(x, list):
        return [real(v) for v in x]
    return x


def plain(x):
    """函式交出的東西換成 JSON 寫得出來的樣子（tuple 當 list），才能跟假例子檔寫的預期比；換不了就用它印出來的字。"""
    try:
        return json.loads(json.dumps(x, ensure_ascii=False))
    except (TypeError, ValueError):
        return repr(x)


import os
home = os.getcwd()
rows = []
for number, case in enumerate(job["cases"], 1):
    place = os.path.join(home, "case{}".format(number))   # 每一題一個自己的空資料夾，題跟題不互相看到對方寫的檔
    os.makedirs(place)
    os.chdir(place)
    for path, text in (case.get("先有的檔") or {}).items():
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        open(path, "w", encoding="utf-8").write(text)
    want = case["預期"]
    raises = isinstance(want, dict) and "丟出" in want
    try:
        got = func(*real(case["參數"]))
    except Exception as e:
        ok = raises and type(e).__name__ == want["丟出"] and ("訊息" not in want or str(e) == want["訊息"])
        rows.append({"名字": case["名字"], "對": ok, "給了": "raised " + type(e).__name__ + ": " + str(e), "參數": case["參數"], "預期": want})
        continue
    ok = (not raises) and plain(got) == want
    gave = repr(got)
    for path, text in (case.get("跑完的檔") or {}).items():   # 跑完以後這個檔要在、裡面的字要一樣
        have = open(path, encoding="utf-8").read() if os.path.exists(path) else None
        if have != text:
            ok = False
            gave += "; file {}: {}".format(path, "not there" if have is None else repr(have))
    rows.append({"名字": case["名字"], "對": ok, "給了": gave, "參數": case["參數"], "預期": want})
os.chdir(home)
json.dump({"rows": rows}, open("result.json", "w", encoding="utf-8"), ensure_ascii=False)
'''


def arguments_of(data, case):
    """一題的參數：寫了「參數」就是它；只寫「輸入」（舊的寫法：整個給最後一個參數）就接在「參數前面」後面。"""
    if "參數" in case:
        return case["參數"]
    return list(data.get("參數前面", [])) + [case["輸入"]]


def language_of(folder):
    """這支單元用什麼語言：讀 mode.txt 或 模式.txt 的 language/語言 欄位；沒有就是 python。"""
    base = Path(folder).resolve()
    alias = {"py": "python", "python": "python", "rust": "rust", "c": "c", "ts": "typescript", "typescript": "typescript", "go": "go"}
    for cand in (base / "mode.txt", base / "模式.txt", base.parent / "mode.txt", base.parent / "模式.txt"):
        if not cand.is_file():
            continue
        for line in cand.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            for prefix in ("language:", "lang:", "語言：", "語言:"):
                if s.lower().startswith(prefix):
                    raw = s[len(prefix):].strip().lower()
                    return alias.get(raw, raw)
    return "python"


RUST_HEAD = r'''
fn judge1_said(e: Box<dyn std::any::Any + Send>) -> String {
    if let Some(s) = e.downcast_ref::<&str>() {
        return s.to_string();
    }
    if let Some(s) = e.downcast_ref::<String>() {
        return s.clone();
    }
    "(no message)".to_string()
}

// 小數的答案：加的順序不同最後一位就會差，所以一題可以寫「差多少以內」，用這個比（11/25）
trait Judge1Close {
    fn judge1_close(&self, want: &Self, tolerance: f64) -> bool;
}
impl Judge1Close for f32 {
    fn judge1_close(&self, want: &Self, tolerance: f64) -> bool {
        (self.is_nan() && want.is_nan()) || self == want || ((*self as f64) - (*want as f64)).abs() <= tolerance
    }
}
impl Judge1Close for f64 {
    fn judge1_close(&self, want: &Self, tolerance: f64) -> bool {
        (self.is_nan() && want.is_nan()) || self == want || (self - want).abs() <= tolerance
    }
}
impl<T: Judge1Close> Judge1Close for Vec<T> {
    fn judge1_close(&self, want: &Self, tolerance: f64) -> bool {
        self.len() == want.len() && self.iter().zip(want.iter()).all(|(a, b)| a.judge1_close(b, tolerance))
    }
}
impl<T: Judge1Close> Judge1Close for Option<T> {
    fn judge1_close(&self, want: &Self, tolerance: f64) -> bool {
        match (self, want) {
            (Some(a), Some(b)) => a.judge1_close(b, tolerance),
            (None, None) => true,
            _ => false,
        }
    }
}
impl<T: Judge1Close> Judge1Close for Result<T, String> {
    fn judge1_close(&self, want: &Self, tolerance: f64) -> bool {
        match (self, want) {
            (Ok(a), Ok(b)) => a.judge1_close(b, tolerance),
            (Err(a), Err(b)) => a == b,
            _ => false,
        }
    }
}

fn judge1_line(number: usize, ok: bool, gave: String) {
    println!("JUDGE1\t{}\t{}\t{}", number, ok, gave.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t"));
}

fn main() {
    std::panic::set_hook(Box::new(|_| {}));
'''

RUST_CASE = r'''
    {
        let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let got = %s(%s);
            let ok = got == (%s);
            (ok, format!("{:?}", got))
        }));
        match r {
            Ok((ok, gave)) => judge1_line(%d, ok, gave),
            Err(e) => judge1_line(%d, false, format!("panicked: {}", judge1_said(e))),
        }
    }
'''


RUST_CASE_CLOSE = r'''
    {
        let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let got = %s(%s);
            let ok = got.judge1_close(&(%s), %s as f64);
            (ok, format!("{:?}", got))
        }));
        match r {
            Ok((ok, gave)) => judge1_line(%d, ok, gave),
            Err(e) => judge1_line(%d, false, format!("panicked: {}", judge1_said(e))),
        }
    }
'''


def rust_program(name, types, front, code, cases):
    """排成一個 .rs 檔的字：型別 → 放在前面的函式 → 這個函式 → main（每一題一段）。"""
    parts = [types.strip("\n"), front.strip("\n"), code.strip("\n"), RUST_HEAD.strip("\n")]
    for number, case in enumerate(cases, 1):
        arguments = ", ".join(str(a) for a in case["參數"])
        if case.get("差多少以內") is not None:   # 小數的答案：不比每個 bit，比差多少以內
            parts.append(RUST_CASE_CLOSE.strip("\n") % (name, arguments, case["預期"], case["差多少以內"], number, number))
        else:
            parts.append(RUST_CASE.strip("\n") % (name, arguments, case["預期"], number, number))
    parts.append("}")
    return "\n\n".join(part for part in parts if part) + "\n"


def types_text(folder):
    """放在最前面的型別：引擎共用的那一份（上一層資料夾的 型別.rs，有的話）→ 引擎裡前面幾支自己的 型別.rs → 這一支自己的 型別.rs（有的話）。"""
    folder = Path(folder).resolve()
    from zhiyi.pipeline import passed_functions
    paths = [folder.parent / "型別.rs"]
    for other in passed_functions.engine_c_parts(folder):   # 11/29：C 的支的 型別.rs（extern "C" 的宣告），不管早晚都放
        if language_of(folder) == "rust":
            paths.append(other / "型別.rs")
    for other in passed_functions.earlier_parts(folder):   # 引擎裡前面幾支自己的型別：它們的函式被放在前面的時候要用
        if language_of(other) == "c":
            continue
        paths.append(other / "型別.rs")              # （11/25：tokenize 叫 split_text，split_text 自己的 Class 沒放進來，整個檔編不過）
    paths.append(folder / "型別.rs")
    parts = []
    for path in paths:
        if path.exists():
            parts.append(path.read_text(encoding="utf-8").strip("\n"))
    return "\n\n".join(parts)


def crates_of(folder):
    """這一支可以用的外面的套件（kai 准的才有）：回 (放編好零件的資料夾 或 None, 套件的名字)。
    在這一支或上一層（引擎）的 套件/ 裡：名單.txt 一行一個名字，旁邊是先編好的 *.rlib。"""
    folder = Path(folder).resolve()
    for place in (folder / "套件", folder.parent / "套件"):
        listed = place / "名單.txt"
        if listed.exists():
            return place, [line.strip() for line in listed.read_text(encoding="utf-8").splitlines() if line.strip()]
    return None, []


def crate_flags(place, names, where):
    """rustc 要多帶的那幾個字：-L <where> --extern 名字=<where>/lib名字-….rlib。where 是編的時候那幾個零件所在的路徑。"""
    flags = ["-L", where]
    for name in names:
        found = sorted(place.glob("lib{}-*.rlib".format(name)))
        if found:
            flags += ["--extern", "{}={}/{}".format(name, where, found[0].name)]
    return flags


def c_parts_source(folder_of_py):
    """引擎裡前面幾支是 C 的（11/29）：[(那一支的名字, 一個 .c 的字)]——那一支的 型別.h ＋ 它每個函式最後一場全過的程式。
    考 Rust 的函式、接成執行檔的時候，把它們各編成一個小的程式庫連進來（C 的程式不能貼進 Rust 檔）。"""
    from zhiyi.pipeline import passed_functions
    found = []
    for other in passed_functions.engine_c_parts(folder_of_py):   # 11/29：C 的支不管早晚都連（cpu_c 比 matvec 晚開始）
        rows = passed_functions.part_functions(other)
        if not rows:
            continue
        header = other / "型別.h"
        text = C_PRELUDE + "\n" + (header.read_text(encoding="utf-8") if header.exists() else "") + "\n\n" + "\n\n".join(code for _, code, _ in rows) + "\n"
        found.append((other.name, text))
    return found


C_BUILD = "-std=gnu11 -O2 -mavx2 -mfma -fPIC -fno-semantic-interposition -Wall -Wno-unused-function"


def c_libraries(parts, where):
    """把 c_parts_source 的每一支在 where 編成 libjudge1c_<k>.a：回 (要先跑的那一串 shell 指令, rustc 要多帶的字)。"""
    commands, flags = [], []
    for k, (_, text) in enumerate(parts):
        (Path(where) / "judge1c_{}.c".format(k)).write_text(text, encoding="utf-8")
        commands.append("gcc {} -c judge1c_{k}.c -o judge1c_{k}.o 2>> compile_c.txt && ar rcs libjudge1c_{k}.a judge1c_{k}.o".format(C_BUILD, k=k))
        flags.append("-l static=judge1c_{}".format(k))
    if flags:
        flags = ["-L native=."] + flags
    return commands, flags


def check_rust(code, data, cases, folder_of_py, front):
    """Rust 的考法：回的樣子跟 check 一樣，多一格「警告」（編得過但編譯器有話說的時候）。"""
    types = types_text(folder_of_py)
    folder = agent_entry.workspace("judge1-考-{}-{}".format(data["函式"], int(time.time() * 1000) % 100000000))
    try:
        (folder / "main.rs").write_text(rust_program(data["函式"], types, front, code, cases), encoding="utf-8")
        # 結果都寫在檔裡再讀回來，不從印出來的字拿（印超過 8000 字會被切）
        place, names = crates_of(folder_of_py)
        extra = ""
        if place is not None:   # 工作箱沒有網路、看不到家目錄：把編好的零件複製進去
            import shutil
            shutil.copytree(place, folder / "deps", ignore=shutil.ignore_patterns("*.md", "*.txt", "Cargo.*", ".gitignore"))
            extra = " " + " ".join(crate_flags(place, names, "deps"))
        c_commands, c_flags = c_libraries(c_parts_source(folder_of_py), folder)   # 11/29：前面幾支是 C 的，先編好連進來
        if c_flags:
            extra += " " + " ".join(c_flags)
        command = "".join(c + "; " for c in c_commands) + "rustc --edition 2021 -A dead_code" + extra + " main.rs -o main 2> compile.txt; if [ -x main ]; then ./main > result.txt 2> run.txt; echo $? > code.txt; fi"
        agent_entry.execute_bash(command, folder)
        compiled = (folder / "main").exists()
        said = (folder / "compile.txt").read_text(encoding="utf-8") if (folder / "compile.txt").exists() else ""
        if (folder / "compile_c.txt").exists() and (folder / "compile_c.txt").read_text(encoding="utf-8").strip():
            said = "前面幾支 C 的部分 gcc 說的：\n" + (folder / "compile_c.txt").read_text(encoding="utf-8").strip() + "\n" + said
        printed = (folder / "result.txt").read_text(encoding="utf-8") if (folder / "result.txt").exists() else ""
        ended = (folder / "code.txt").read_text(encoding="utf-8").strip() if (folder / "code.txt").exists() else ""
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
    rows = [{"名字": c["名字"], "對": False, "給了": "（程式編不過）", "參數": c["參數"], "預期": c["預期"]} for c in cases]
    if not compiled:
        return {"過了": 0, "題數": len(rows), "題": rows, "載入": "rustc 編不過：\n" + said.strip()[-4000:]}
    for line in printed.splitlines():
        if not line.startswith("JUDGE1\t"):
            continue
        _, number, ok, gave = line.split("\t", 3)
        rows[int(number) - 1]["對"] = ok == "true"
        rows[int(number) - 1]["給了"] = gave
    for row in rows:
        if row["給了"] == "（程式編不過）":
            row["給了"] = "（跑到這一題以前程式就停了，結束碼 {}）".format(ended)
    result = {"過了": sum(1 for r in rows if r["對"]), "題數": len(rows), "題": rows}
    if said.strip():
        result["警告"] = said.strip()[-3000:]
    return result


C_PRELUDE = """#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>
#include <stdbool.h>
"""   # 每一個 C 的檔最前面都放這幾個：考的時候、Rust 考的時候連 C、harness build 用同一份（11/29：build 少了這幾行，bool 認不得）

C_HEAD = C_PRELUDE + r"""
#define JUDGE1_SHOW(x) _Generic((x), float: judge1_show_f, double: judge1_show_f, \
    signed char: judge1_show_i, short: judge1_show_i, int: judge1_show_i, long: judge1_show_i, long long: judge1_show_i, \
    unsigned char: judge1_show_u, unsigned short: judge1_show_u, unsigned int: judge1_show_u, unsigned long: judge1_show_u, \
    unsigned long long: judge1_show_u, _Bool: judge1_show_u, char: judge1_show_i)(x)
static char judge1_buf[4096];
static size_t judge1_at = 0;
static void judge1_put(const char *s) { size_t n = strlen(s); if (judge1_at + n < sizeof judge1_buf) { memcpy(judge1_buf + judge1_at, s, n); judge1_at += n; judge1_buf[judge1_at] = 0; } }
static void judge1_show_f(double x) { char t[64]; snprintf(t, sizeof t, "%.9g", x); judge1_put(t); }
static void judge1_show_i(long long x) { char t[64]; snprintf(t, sizeof t, "%lld", x); judge1_put(t); }
static void judge1_show_u(unsigned long long x) { char t[64]; snprintf(t, sizeof t, "%llu", x); judge1_put(t); }
#include <sys/mman.h>
#include <unistd.h>
/* 交給函式的陣列用這個做：陣列放在一頁的最尾端，下一頁不准讀寫——函式多讀或多寫一格就當場停（11/29：工作箱裡 AddressSanitizer 跑不起來，UBSan 抓不到用指標讀到外面）。
   JUDGE1_ARRAY(int8_t, 4, 1, 2, 3, 4) → 一個 int8_t *，4 格；0 格也可以（指到那一頁的尾端）。 */
static void *judge1_fence(size_t bytes) {
    size_t page = (size_t)sysconf(_SC_PAGESIZE);
    size_t pages = (bytes + page - 1) / page + 1;
    char *base = mmap(NULL, pages * page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (base == MAP_FAILED) { fprintf(stderr, "judge1_fence: mmap failed\n"); exit(97); }
    mprotect(base + (pages - 1) * page, page, PROT_NONE);
    return base + (pages - 1) * page - bytes;
}
#define JUDGE1_ARRAY(type, count, ...) ((type *)memcpy(judge1_fence(sizeof(type) * (count)), (type[]){__VA_ARGS__}, sizeof(type) * (count)))
#define JUDGE1_ZEROS(type, count) ((type *)memset(judge1_fence(sizeof(type) * (count)), 0, sizeof(type) * (count)))
static int judge1_same(double got, double want, double tolerance) {
    if (isnan(got) && isnan(want)) return 1;
    if (got == want) return 1;
    return tolerance >= 0 && fabs(got - want) <= tolerance;
}
"""


C_FLAGS = "-std=gnu11 -O1 -g -mavx2 -mfma -fsanitize=undefined,bounds-strict -fno-sanitize-recover=all -Wall -Wno-unused-function -Wno-unused-variable -Wno-tautological-compare"


def check_c(code, data, cases, folder_of_py, front):
    """C 的考法：回的樣子跟 check_rust 一樣。"""
    header = Path(folder_of_py) / "型別.h"
    types = header.read_text(encoding="utf-8") if header.exists() else ""
    folder = agent_entry.workspace("judge1-考-{}-{}".format(data["函式"], int(time.time() * 1000) % 100000000))
    try:
        (folder / "main.c").write_text(c_case_program.c_program(C_HEAD, data["函式"], types, front, code, cases), encoding="utf-8")
        runs = "; ".join("./main {k} >> result.txt 2>> run.txt || echo \"JUDGE1\t{k}\tfalse\t（這一題當場停了，結束碼 $?）\" >> result.txt".format(k=k)
                         for k in range(1, len(cases) + 1))
        command = "gcc " + C_FLAGS + " main.c -o main -lm 2> compile.txt; if [ -x main ]; then touch result.txt run.txt; " + runs + "; fi"
        agent_entry.execute_bash(command, folder)
        compiled = (folder / "main").exists()
        said = (folder / "compile.txt").read_text(encoding="utf-8") if (folder / "compile.txt").exists() else ""
        printed = (folder / "result.txt").read_text(encoding="utf-8") if (folder / "result.txt").exists() else ""
        stopped = (folder / "run.txt").read_text(encoding="utf-8") if (folder / "run.txt").exists() else ""
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
    rows = [{"名字": c["名字"], "對": False, "給了": "（程式編不過）", "參數": c["參數"], "預期": c["預期"]} for c in cases]
    if not compiled:
        return {"過了": 0, "題數": len(rows), "題": rows, "載入": "gcc 編不過：\n" + said.strip()[-4000:]}
    for line in printed.splitlines():
        if not line.startswith("JUDGE1\t"):
            continue
        _, number, ok, gave = line.split("\t", 3)
        row = rows[int(number) - 1]
        if row["給了"] != "（程式編不過）":   # 同一題印了兩行（印完才當掉）：留第一行，當掉的事實接在後面
            row["給了"] += "｜" + gave
            row["對"] = False
            continue
        row["對"] = ok == "true"
        row["給了"] = gave
    for row in rows:
        if row["給了"] == "（程式編不過）":
            row["給了"] = "（這一題沒有印出結果）"
    result = {"過了": sum(1 for r in rows if r["對"]), "題數": len(rows), "題": rows}
    if said.strip():
        result["警告"] = said.strip()[-3000:]
    if stopped.strip():
        result["警告"] = (result.get("警告", "") + "\n跑的時候說的話：\n" + stopped.strip()[-3000:]).strip()
    return result


TS_RUNNER_TAIL = r'''
import fs from "node:fs";
import util from "node:util";

const job = JSON.parse(fs.readFileSync("job.json", "utf8"));
const rows: Array<Record<string, unknown>> = [];
const targetFn = __JUDGE1_TARGET__;

function deepEq(a: unknown, b: unknown): boolean {
  return util.isDeepStrictEqual(a, b);
}

// Property cases are evaluated in Python (property_core.evaluate_rows) so the rules stay language-agnostic.
// Capture non-finite numbers before JSON.stringify turns NaN/Infinity into null.
function hasNonFinite(v: unknown): boolean {
  if (typeof v === "number") return !Number.isFinite(v);
  if (Array.isArray(v)) return v.some(hasNonFinite);
  if (v !== null && typeof v === "object") return Object.values(v as Record<string, unknown>).some(hasNonFinite);
  return false;
}

for (const item of job.cases) {
  const want = item["預期"];
  const raises = want !== null && typeof want === "object" && !Array.isArray(want) && Object.prototype.hasOwnProperty.call(want, "丟出");
  try {
    const got = targetFn(...item["參數"]);
    const plain = got === undefined ? null : JSON.parse(JSON.stringify(got));
    const props = want !== null && typeof want === "object" && !Array.isArray(want) && Object.prototype.hasOwnProperty.call(want, "性質");
    if (props && !raises) {
      rows.push({ "名字": item["名字"], "對": false, "給了": JSON.stringify(plain), "參數": item["參數"], "預期": want, "_raw": plain, "_non_finite": hasNonFinite(got) });
    } else {
      const ok = !raises && deepEq(plain, want);
      rows.push({ "名字": item["名字"], "對": ok, "給了": JSON.stringify(plain), "參數": item["參數"], "預期": want });
    }
  } catch (e: unknown) {
    const err = e as { name?: string; message?: string };
    const ename = err?.name || "Error";
    const emsg = err?.message || String(e);
    const wantType = raises ? String((want as Record<string, unknown>)["丟出"]) : "";
    const hasMsg = raises && Object.prototype.hasOwnProperty.call(want, "訊息");
    const ok = raises && (ename === wantType || wantType === "Error") && (!hasMsg || emsg === String((want as Record<string, unknown>)["訊息"]));
    rows.push({ "名字": item["名字"], "對": ok, "給了": `threw ${ename}: ${emsg}`, "參數": item["參數"], "預期": want });
  }
}
fs.writeFileSync("result.json", JSON.stringify({ rows }), "utf8");
'''


def _strip_ts_exports(src):
    import re
    return re.sub(r"(?m)^export\s+(?=(?:async\s+)?function\b|type\b|interface\b|const\b|let\b|class\b)", "", src)


TSC_FLAGS = ["--noEmit", "--strict", "--target", "es2022", "--lib", "es2022", "--module", "esnext", "--skipLibCheck"]


def _design_return_type(folder_of_unit, name):
    """design.md 寫的這個函式交出什麼型別（沒有 design.md 或找不到這個函式就是空的）。"""
    from zhiyi import paths as zhiyi_paths
    from zhiyi.pipeline import kp_design
    design = zhiyi_paths.find_design(Path(folder_of_unit))
    if not design.is_file():
        return ""
    functions = kp_design.parse_design_md(design.read_text(encoding="utf-8"))["functions"]
    return next((f["ret"] for f in functions if f["name"] == name), "")


def typecheck_typescript(name, types_txt, front, code, cases, folder_of_unit):
    """node 只會拿掉型別、不檢查，所以先交給 TypeScript 自己的型別檢查器 tsc（#30）：每一題寫成真的呼叫，
    參數個數、參數型別、預期型別不對都會被擋。回 None＝過；回字串＝不過的原因（找不到 tsc 也算不過）。
    tsc 只讀檔、不執行程式，所以不進沙盒。"""
    import shutil
    import subprocess
    import tempfile
    tsc_bin = shutil.which("tsc")
    if not tsc_bin:
        return "找不到 tsc（TypeScript 型別檢查器）：請先 npm install -g typescript"
    source = ts_typecheck_program.ts_typecheck_program(name, _design_return_type(folder_of_unit, name), types_txt, front, code, cases)
    with tempfile.TemporaryDirectory(prefix="zhiyi-tsc-") as tmp:
        (Path(tmp) / "check.ts").write_text(source, encoding="utf-8")
        done = subprocess.run([tsc_bin, *TSC_FLAGS, "check.ts"], cwd=tmp, capture_output=True, text=True, timeout=180, check=False)
    if done.returncode == 0:
        return None
    return "tsc 型別檢查不過：\n" + (done.stdout + done.stderr).strip()[-3000:]


def _all_failed(cases, shown, why):
    """整支載不進來（編不過、型別檢查不過）：每一題都算不對，「載入」是原因。"""
    rows = [{"名字": c["名字"], "對": False, "給了": shown, "參數": c["參數"], "預期": c["預期"]} for c in cases]
    return {"過了": 0, "題數": len(rows), "題": rows, "載入": why}


def check_typescript(code, data, cases, folder_of_unit, front):
    """TypeScript 考法：先用 tsc 看型別，再利用 Node.js 原生 strip-types 在 bwrap 沙盒直接執行 .ts 並比對 JSON 結果。"""
    import shutil
    types_path = Path(folder_of_unit) / "types.ts"
    types_txt = types_path.read_text(encoding="utf-8") if types_path.is_file() else ""
    type_problem = typecheck_typescript(data["函式"], types_txt, front, code, cases, folder_of_unit)
    if type_problem:
        return _all_failed(cases, "（型別檢查不過）", type_problem)
    job = {"func": data["函式"], "cases": cases}
    ts_src = "\n\n".join(p for p in (
        _strip_ts_exports(types_txt).strip(),
        _strip_ts_exports(front).strip(),
        _strip_ts_exports(code).strip(),
        TS_RUNNER_TAIL.replace("__JUDGE1_TARGET__", data["函式"]).strip(),
    ) if p) + "\n"
    folder = agent_entry.workspace("judge1-考-{}-{}".format(data["函式"], int(time.time() * 1000) % 100000000))
    try:
        (folder / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        (folder / "run.ts").write_text(ts_src, encoding="utf-8")
        node_bin = shutil.which("node") or "node"
        printed, _ = agent_entry.execute_bash(f'"{node_bin}" run.ts 2> err.txt', folder)
        err_txt = (folder / "err.txt").read_text(encoding="utf-8") if (folder / "err.txt").exists() else ""
        result_path = folder / "result.json"
        try:
            out = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out = {"load": "node 載入／語法失敗：\n" + (err_txt or printed).strip()[-3000:]}
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if "load" in out:
        return _all_failed(cases, "（程式載不進來）", out["load"])
    rows = out["rows"]
    property_core.evaluate_rows(rows)
    return {"過了": sum(1 for r in rows if r["對"]), "題數": len(rows), "題": rows}


def check_go(code, data, cases, folder_of_unit, front):
    """Go 考法：組出臨時 main.go + go.mod，在 bwrap 沙盒裡用 go run 執行並比對每題結果。"""
    import shutil
    types_path = Path(folder_of_unit) / "types.go"
    types_txt = types_path.read_text(encoding="utf-8") if types_path.is_file() else ""
    folder = agent_entry.workspace("judge1-考-{}-{}".format(data["函式"], int(time.time() * 1000) % 100000000))
    try:
        (folder / "go.mod").write_text("module zhiyicase\n\ngo 1.22\n", encoding="utf-8")
        (folder / "main.go").write_text(go_case_program.go_program(data["函式"], types_txt, front, code, cases), encoding="utf-8")
        go_bin = shutil.which("go") or "go"
        agent_entry.execute_bash(f'GOCACHE=$PWD/.gocache GOPATH=$PWD/.gopath "{go_bin}" run main.go > result.txt 2> compile.txt', folder)
        said = (folder / "compile.txt").read_text(encoding="utf-8") if (folder / "compile.txt").exists() else ""
        printed = (folder / "result.txt").read_text(encoding="utf-8") if (folder / "result.txt").exists() else ""
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    rows = [{"名字": c["名字"], "對": False, "給了": "（程式編不過）", "參數": c["參數"], "預期": c["預期"]} for c in cases]
    if not any(line.startswith("JUDGE1\t") for line in printed.splitlines()):
        return {"過了": 0, "題數": len(rows), "題": rows, "載入": "go run 編不過／跑不起來：\n" + (said or printed).strip()[-4000:]}
    for line in printed.splitlines():
        if not line.startswith("JUDGE1\t"):
            continue
        _, number, ok, gave = line.split("\t", 3)
        row = rows[int(number) - 1]
        row["對"] = ok == "true"
        row["給了"] = gave
    return {"過了": sum(1 for r in rows if r["對"]), "題數": len(rows), "題": rows}


def check(code, cases_path, front="", fakes=""):
    """回 {"過了", "題數", "題": [{"名字", "對", "給了", "參數", "預期"}]}；程式載不進來時多一格 "載入"（錯誤的字），每一題都算不對。"""
    data = json.loads(Path(cases_path).read_text(encoding="utf-8"))
    lang = language_of(Path(cases_path).resolve().parent)
    if lang == "rust":
        cases = [{"名字": c["名字"], "參數": arguments_of(data, c), "預期": c.get("預期"), "差多少以內": c.get("差多少以內")} for c in data["題"]]
        return check_rust(code, data, cases, Path(cases_path).resolve().parent, front)
    if lang == "c":
        cases = [{"名字": c["名字"], "參數": arguments_of(data, c), "預期": c.get("預期"), "差多少以內": c.get("差多少以內"),
                  "準備": c.get("準備"), "看": c.get("看")} for c in data["題"]]
        return check_c(code, data, cases, Path(cases_path).resolve().parent, front)
    if lang == "typescript":
        cases = [{"名字": c["名字"], "參數": arguments_of(data, c), "預期": c.get("預期")} for c in data["題"]]
        return check_typescript(code, data, cases, Path(cases_path).resolve().parent, front)
    if lang == "go":
        cases = [{"名字": c["名字"], "參數": arguments_of(data, c), "預期": c.get("預期")} for c in data["題"]]
        return check_go(code, data, cases, Path(cases_path).resolve().parent, front)
    imports_path = Path(cases_path).resolve().parent / "import.txt"
    imports = imports_path.read_text(encoding="utf-8") if imports_path.exists() else ""
    job = {"func": data["函式"], "fakes": fakes, "front": imports + "\n" + front, "code": code,
           "cases": [{"名字": c["名字"], "參數": arguments_of(data, c), "預期": c.get("預期"),
                      "先有的檔": c.get("先有的檔"), "跑完的檔": c.get("跑完的檔")} for c in data["題"]]}
    folder = agent_entry.workspace("judge1-考-{}-{}".format(data["函式"], int(time.time() * 1000) % 100000000))
    try:
        (folder / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        (folder / "inner.py").write_text(INNER, encoding="utf-8")
        printed, _ = agent_entry.execute_bash("python3 inner.py", folder)
        # 結果寫在工作箱資料夾的 result.json，不從印出來的字拿：execute_bash 印超過 8000 字會切掉，
        # 11/24 每一題多帶參數和預期以後，假例子大的函式（match_rules、run_tool、run_function）結果被切、整份算 0 分。
        result_path = folder / "result.json"
        try:
            out = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out = {"load": "跑不起來：" + printed.strip()[-300:]}
    finally:
        import shutil
        shutil.rmtree(folder, ignore_errors=True)
    if "load" in out:
        rows = [{"名字": c["名字"], "對": False, "給了": "（程式載不進來）", "參數": c["參數"], "預期": c["預期"]} for c in job["cases"]]
        return {"過了": 0, "題數": len(rows), "題": rows, "載入": out["load"]}
    rows = out["rows"]
    property_core.evaluate_rows(rows)
    return {"過了": sum(1 for r in rows if r["對"]), "題數": len(rows), "題": rows}


# The result keeps the exam's own facts as recorded (in 場.jsonl / 寫_check.json, and some are compared in code,
# such as "（程式編不過）"). For English output, check_text says the fixed phrases among them in English.
FACT_EN = (
    ("（程式編不過）", "(the program did not compile)"),
    ("（程式載不進來）", "(the program could not be loaded)"),
    ("（型別檢查不過）", "(type check failed)"),
    ("（這一題沒有印出結果）", "(this case printed no result)"),
    ("前面幾支 C 的部分 gcc 說的：", "What gcc said about the earlier C parts:"),
    ("rustc 編不過：", "rustc could not compile it:"),
    ("gcc 編不過：", "gcc could not compile it:"),
    ("找不到 tsc（TypeScript 型別檢查器）：請先 npm install -g typescript",
     "tsc (the TypeScript type checker) not found: run npm install -g typescript first"),
    ("tsc 型別檢查不過：", "tsc type check failed:"),
    ("node 載入／語法失敗：", "node failed to load it / syntax error:"),
    ("go run 編不過／跑不起來：", "go run could not compile or run it:"),
    ("跑的時候說的話：", "What it said while running:"),
    ("跑不起來：", "Could not run: "),
)
FACT_EN_RE = (
    (re.compile(r"（跑到這一題以前程式就停了，結束碼 (-?\d+)）"), r"(the program stopped before this case, exit code \1)"),
    (re.compile(r"（這一題當場停了，結束碼 (-?\d+)）"), r"(this case crashed, exit code \1)"),
    (re.compile(r"^它沒有寫出 (\S+)$"), r"it did not write \1"),
)


def fact_text(text):
    """One of the exam's recorded facts, in the current language (see FACT_EN); zh-TW gets it as recorded."""
    text = str(text)
    if get_lang() == "zh-TW":
        return text
    for zh, en in FACT_EN:
        text = text.replace(zh, en)
    for pattern, en in FACT_EN_RE:
        text = pattern.sub(en, text)
    return text


def check_text(cases_path, result):
    """寫_check.txt 的字：第一行總數，沒過的每一題一行（題名｜實際｜不對），程式載不進來另外一行。"""
    passed, failed = result["過了"], result["題數"] - result["過了"]
    lines = [msg("Cases file {} | cases: {} passed, {} failed".format(Path(cases_path).name, passed, failed),
                 "假例子檔 {}｜假例子 {} 對 {} 不對".format(Path(cases_path).name, passed, failed))]
    if "載入" in result:
        lines.append(msg("  - the program could not be loaded | {} | FAIL", "  - 程式載不進來｜{}｜不對").format(fact_text(result["載入"])))
    if "警告" in result:
        lines.append(msg("  - compiler warnings (it compiles):\n", "  - 編譯器的警告（編得過）：\n") + fact_text(result["警告"]))
    for row in result["題"]:
        if not row["對"]:
            lines.append(msg("  - {} | actual: {} | FAIL", "  - {}｜實際：{}｜不對").format(row["名字"], fact_text(row["給了"])))
    return "\n".join(lines) + "\n"


def main():
    paths = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(paths) != 2:
        sys.exit(msg("Usage: python3 -m zhiyi.pipeline.exam <program file> <cases file> [--前面=<py file>] [--假的=<py file>]",
                     "用法：python3 -m zhiyi.pipeline.exam <程式檔> <假例子檔> [--前面=<py 檔>] [--假的=<py 檔>]"))
    extra = {"前面": "", "假的": ""}
    for a in sys.argv[1:]:
        for key in extra:
            if a.startswith("--{}=".format(key)):
                extra[key] = Path(a.split("=", 1)[1]).read_text(encoding="utf-8")
    result = check(Path(paths[0]).read_text(encoding="utf-8"), paths[1], extra["前面"], extra["假的"])
    print(json.dumps(result, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()

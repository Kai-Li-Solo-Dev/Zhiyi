#!/usr/bin/env bash
# 送.sh：把一個函式的 prompt 送給預設本機 AI（gemma4 / Gemma 4 E4B IT 壬 LoRA 跑 2060 Direct；2060 忙線自動退回 DeepSeek 1017 Direct），拿假例子跑，印出報告。judge1.0 那一頁的第 4 步。
# 換 AI：JUDGE1_MODEL=gemma4（預設，2060）、gemma4-e4b、gemma4-base、deepseek；或在這支 py 的資料夾的 模式.txt 寫「誰寫：那個名字」（不給預設就是 gemma4；顯卡被佔用或負載過高時 gemma4 自動退回 deepseek）。
# 其他本機或雲端模型（例如自己架的 llama-server）：在 zhiyi.toml 的 builder slot 設定 OpenAI 相容端點或 mode = "command"。場.jsonl 每一行記「模型」。
# 誰用：設計 prompt 的 agent，寫好 prompt 和假例子以後自己打。
# 用法：送.sh <prompt 檔> <假例子檔>
#   prompt 檔和假例子檔放在這支 py 的資料夾（在外面的 py工作/ 底下，例 ~/history/harness/py工作/<py 名字>/），旁邊要有 設計.md 和 import.txt（沒有要 import 的就放空檔）。
# 做什麼（都不用想的事，照順序）：
#   0. 對函式清單（函式清單.py）：設計.md 的函式跟記下的不一樣，或要送的不在清單裡，不送、印法。
#   0b. 這支 py 其他已經寫好、過了的函式（已有的函式.py）：考的時候放在前面，送出去的 prompt 接上「not in your file」那一段。
#   1. 本機模型：顯卡忙就退回 DeepSeek（gemma4）或不送（gemma4-base）。
#   2. 本機模型沒開：在使用表（ZHIYI_SCHEDULE_FILE，沒有這個檔就略過）登記、開起來。本來就開著的不動它。
#   3. 用 寫_code_direct.py 一次直出，交給 考.py 跑測試案例。
#   4. 是這支開的模型，跑完關掉、在使用表註明歸還。
#   5. 最後一行說這一場全過了沒；沒全過結束碼不是 0。
# 不做什麼：不看 prompt 寫得好不好、不改任何 prompt 或假例子、不重送。
# 一次只跑一場：同時打兩次，第二次會等第一次跑完。
# 整支包在 main 裡：bash 是邊讀邊跑的，11/24 00:00 這支跑到一半被另一個對話存檔，收尾那一段讀到換過的字就壞了
# （沒記 場.jsonl、模型沒關、使用表沒歸還）。包成函式，bash 會先把整支讀完才開始跑，中途檔被改也照開跑時的那一份做完。
main() {
set -uo pipefail

# Run every Python step with the interpreter that runs Zhiyi (server.py passes it as ZHIYI_PYTHON),
# so the zhiyi package is importable even when that venv is not activated.
PY="${ZHIYI_PYTHON:-python3}"
# Messages in the configured language (zhiyi.config.get_lang): say "<English>" "<中文>"
ZLANG=$("$PY" -c 'from zhiyi.config import get_lang; print(get_lang())' 2>/dev/null)
say() { if [ "$ZLANG" = zh-TW ]; then echo "$2"; else echo "$1"; fi; }
t() { if [ "$ZLANG" = zh-TW ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }   # the same, without a newline (inside a message)
# exit 2 = setup or usage problem found before any model was called (build-unit reports it as setup, not as a design failure)

SCHEDULE="${ZHIYI_SCHEDULE_FILE:-}"   # Optional GPU schedule file; skipped if unset or missing
LLAMA_INKLING_BIN="${ZHIYI_LLAMA_BIN:-}"
MODEL=${JUDGE1_MODEL:-}
if [ -n "${JUDGE1_RUNNER:-}" ] && [ "${JUDGE1_RUNNER}" != direct ]; then
    say "error: JUDGE1_RUNNER=${JUDGE1_RUNNER} was removed (#15 phase 1); only direct is left" \
        "error: JUDGE1_RUNNER=${JUDGE1_RUNNER} 已移除（#15 第 1 階段）；只剩 direct" >&2
    exit 2
fi   # 沒給環境變數：下面讀到 prompt 以後看這支單元的 mode.txt / 模式.txt，都沒有則依 zhiyi.toml 模式決定

if [ "$#" -ne 2 ]; then
    sed -n '2,5p' "$0"
    exit 2
fi
prompt=$(realpath "$1")
cases=$(realpath "$2")
beside=import.txt   # 這支 py 的函式共用的東西：Python 是 import.txt；模式.txt 寫「語言：rust」的是 型別.rs（use 和共用的型別）
unit_dir="$(dirname "$cases")"
mode_file="$unit_dir/模式.txt"
[ -f "$mode_file" ] || mode_file="$unit_dir/mode.txt"
[ -f "$mode_file" ] || mode_file="$unit_dir/../模式.txt"   # 引擎裡的一支沒有自己的 模式.txt 就照引擎的（跟 考.py 的 language_of 一樣，11/29）
[ -f "$mode_file" ] || mode_file="$unit_dir/../mode.txt"
if grep -qiE '^(語言|language|lang)[：:][[:space:]]*rust' "$mode_file" 2>/dev/null; then
    beside=型別.rs
    if [ ! -f "$unit_dir/型別.rs" ] && [ -f "$unit_dir/../型別.rs" ]; then
        beside=../型別.rs   # 引擎裡的一支：型別在上一層（整個引擎共用的一份）
    fi
fi
if grep -qiE '^(語言|language|lang)[：:][[:space:]]*c[[:space:]]*$' "$mode_file" 2>/dev/null; then
    beside=型別.h   # C 的一支（11/29）：這一支的 型別.h（#include 和共用的型別），考的時候放最前面
fi
for f in "$prompt" "$cases" "$unit_dir/$beside"; do
    if [ ! -f "$f" ]; then
        say "File not found: $f" "沒有這個檔：$f"
        exit 2
    fi
done

_read_builder() {   # 12/10：也認 writer:（init-unit 和 kp_prep 用的就是 writer；之前這裡不認，writer 被默默忽略）
    [ -f "$1" ] || return 0
    sed -nE 's/^(誰寫|builder|writer)[：:][[:space:]]*//Ip' "$1" | head -1 | tr -d ' \r\n'
}
_slot_label() {   # zhiyi.toml 的 [models.builder] 設的是什麼：command:<程式> 或 url 的 model；沒設就印空的
    "$PY" -c 'import sys
from pathlib import Path
from zhiyi import config, command_backend
slot = config.get_slot("builder", Path(sys.argv[1]))
if command_backend.is_command_slot(slot) and slot.get("command"):
    print("command:" + str(slot["command"][0]))
elif slot.get("url") and slot.get("model"):
    print(str(slot["model"]))' "$unit_dir" 2>/dev/null
}
if [ -z "$MODEL" ] && [ ! -f "$unit_dir/模式.txt" ] && [ ! -f "$unit_dir/mode.txt" ] && [ -f "$unit_dir/../型別.rs" ]; then
    MODEL=$(_read_builder "$unit_dir/../模式.txt")
    [ -n "$MODEL" ] || MODEL=$(_read_builder "$unit_dir/../mode.txt")
fi
if [ -z "$MODEL" ]; then
    MODEL=$(_read_builder "$unit_dir/模式.txt")
    [ -n "$MODEL" ] || MODEL=$(_read_builder "$unit_dir/mode.txt")
fi
if [ -z "$MODEL" ] && [ -f "$unit_dir/本機AI.txt" ]; then
    MODEL=$(tr -d ' \r\n' < "$unit_dir/本機AI.txt")
fi
if [ -z "$MODEL" ]; then
    rt_mode=$("$PY" -c 'from zhiyi import config as zhiyi_config; print(zhiyi_config.get_runtime_mode())' 2>/dev/null || echo hybrid)
    if [ "$rt_mode" = "cloud" ]; then
        MODEL=deepseek
    else
        MODEL=gemma4
    fi
fi
# 每個模型的開法（本機 llama-server 的參數）。模型檔與 LoRA 路徑可用 ZHIYI_GEMMA4_MODEL / ZHIYI_GEMMA4_LORA 覆寫。
LOCAL_CONFIG_MISSING=""
case "$MODEL" in
    gemma4|gemma4-e4b)   # 本機 Code Builder：Gemma 4 E4B IT + LoRA（單卡 :8019，忙線或未設本機路徑時自動退回雲端 [models.builder]）
        PORT=8019; LABEL="Gemma 4 E4B IT (LoRA)"; CARDS="1"; BORROW="2060（Gemma 4 E4B IT＋LoRA，:8019）"; RUNNER=gemma4; ALLOW_FALLBACK=1
        missing_vars=()
        [ -n "$LLAMA_INKLING_BIN" ] || missing_vars+=(ZHIYI_LLAMA_BIN)
        [ -n "${ZHIYI_GEMMA4_MODEL:-}" ] || missing_vars+=(ZHIYI_GEMMA4_MODEL)
        [ -n "${ZHIYI_GEMMA4_LORA:-}" ] || missing_vars+=(ZHIYI_GEMMA4_LORA)
        if [ "${#missing_vars[@]}" -gt 0 ]; then
            LOCAL_CONFIG_MISSING="missing ${missing_vars[*]}"
            SERVER=()
        else
            SERVER=(nice -n 10 taskset -c 0-5 "$LLAMA_INKLING_BIN"
                   -m "$ZHIYI_GEMMA4_MODEL"
                   --lora "$ZHIYI_GEMMA4_LORA"
                   --host 127.0.0.1 --port "$PORT" -c 12288 -ngl 99 -fa on -np 1 --jinja)
        fi ;;
    gemma4-base)   # 本機 Gemma 4 E4B IT 原版（單卡 :8019，對照用，不靜默退回 DeepSeek）
        PORT=8019; LABEL="Gemma 4 E4B IT (base)"; CARDS="1"; BORROW="2060（Gemma 4 E4B IT base，:8019）"; RUNNER=gemma4; ALLOW_FALLBACK=0
        missing_vars=()
        [ -n "$LLAMA_INKLING_BIN" ] || missing_vars+=(ZHIYI_LLAMA_BIN)
        [ -n "${ZHIYI_GEMMA4_MODEL:-}" ] || missing_vars+=(ZHIYI_GEMMA4_MODEL)
        if [ "${#missing_vars[@]}" -gt 0 ]; then
            LOCAL_CONFIG_MISSING="missing ${missing_vars[*]}"
            SERVER=()
        else
            SERVER=(nice -n 10 taskset -c 0-5 "$LLAMA_INKLING_BIN"
                   -m "$ZHIYI_GEMMA4_MODEL"
                   --host 127.0.0.1 --port "$PORT" -c 12288 -ngl 99 -fa on -np 1 --jinja)
        fi ;;
    deepseek)   # 不是本機模型：zhiyi.toml [models.builder] 設定的端點或 CLI（沒設定會報錯），不用顯卡、不登記使用表
        PORT=0; LABEL="[models.builder]"; CARDS=""; BORROW=""; RUNNER=deepseek; SERVER=() ;;
    config)   # 照 zhiyi.toml 的 [models.builder]（任何 command CLI 或 OpenAI 相容 url）；沒設就停，不默默改用別的模型
        LABEL=$(_slot_label)
        if [ -z "$LABEL" ]; then
            say "writer: config, but zhiyi.toml has no [models.builder] (mode = \"command\" + command, or url + model). Nothing was sent. Check with: zhiyi doctor" \
                "writer: config，但 zhiyi.toml 沒有設定 [models.builder]（mode = \"command\" + command，或 url + model）。不送。"
            exit 2
        fi
        PORT=0; CARDS=""; BORROW=""; RUNNER=deepseek; SERVER=() ;;
    *) say "Unknown Builder: $MODEL (gemma4, gemma4-e4b, gemma4-base, deepseek, config; for any other model set [models.builder] in zhiyi.toml and write writer: config)" \
           "不認得的 Builder：$MODEL（gemma4、gemma4-e4b、gemma4-base、deepseek、config；其他模型請在 zhiyi.toml 的 [models.builder] 設定並寫 writer: config）"; exit 2 ;;
esac

exec 9>/tmp/judge1_送.lock
flock 9   # 一次只跑一場

name=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["函式"])' "$cases")
tag="j1-$name-$(date +%m%d-%H%M%S)"

# 關鍵檢查點門檻：直接打 送.sh 或 harness send 也必須通過第 1、2 站關鍵檢查點，禁止繞過 compare-save 或偷塞行數限制。
if ! "$PY" -m zhiyi.pipeline.keypoints check-send "$prompt" "$cases"; then
    exit 1
fi

# 那條法：這支 py 的函式清單第一次送的時候記下來；之後 設計.md 的函式多了、少了、改名了，或要送的函式不在清單裡，都不送。
if ! "$PY" -m zhiyi.pipeline.function_list "$(dirname "$prompt")" "$name"; then
    exit 1
fi

model_up() { curl -sf -m 3 "http://127.0.0.1:$PORT/health" >/dev/null; }

note() {   # 在使用表「登記」那一串的最後加一行，或在自己那一行後面接一句（若無使用表則略過）
    [ -n "${SCHEDULE:-}" ] && [ -f "$SCHEDULE" ] || return 0
    "$PY" - "$SCHEDULE" "$tag" "$1" "$2" <<'EOF'
import re, sys
from pathlib import Path
path, tag, kind, words = sys.argv[1:]
p = Path(path)
lines = p.read_text().split("\n")
if kind == "登記":
    last = max(i for i, l in enumerate(lines) if re.match(r"  - \*\*\d{4}-\d\d-\d\d \d\d:\d\d 登記", l))
    lines.insert(last + 1, words)
else:
    mine = next(i for i, l in enumerate(lines) if f"送.sh {tag}" in l)
    lines[mine] += words
p.write_text("\n".join(lines))
EOF
}

# 這支 py 其他已經寫好、過了的函式：考的時候放在前面，prompt 接上「not in your file」那一段（已有的函式.py）。一個都沒有就照 agent 寫的送。
send_prompt="$prompt"
mapfile -t ready < <("$PY" -m zhiyi.pipeline.passed_functions "$(dirname "$prompt")" "$name" "$prompt")
if [ "${#ready[@]}" = 2 ]; then
    export CHAIN_FRONT="${ready[0]}"
    send_prompt="${ready[1]}"
    say "Existing functions placed in front: $CHAIN_FRONT; prompt sent: $send_prompt" \
        "已有的函式放在前面：$CHAIN_FRONT；送出去的 prompt：$send_prompt"
fi

ALLOW_FALLBACK=${ALLOW_FALLBACK:-1}
[ "${JUDGE1_NO_FALLBACK:-0}" = 1 ] && ALLOW_FALLBACK=0
can_fallback() { [ "$RUNNER" = gemma4 ] && [ "$ALLOW_FALLBACK" = 1 ]; }

fallback_cloud() {
    say "GPU busy / overloaded ($1); falling back to the cloud Builder ([models.builder])." "顯卡忙線／過載（$1），自動改用雲端 Builder（[models.builder]）。"
    RUNNER=deepseek
    LABEL="[models.builder]（顯卡忙線備援）"
}

started=0
server_pid=0
if [ "$RUNNER" != deepseek ]; then   # 下面到 fi 是本機模型才有的：對埠上的模型、登記使用表、開模型
# 埠上已經有伺服器：開的模型檔要跟這次要的一樣（gemma4 和 gemma4-base 都用 8019），不一樣就退回雲端（gemma4）或不送（gemma4-base）
if model_up; then
    want_gguf=$(printf '%s\n' "${SERVER[@]}" | grep -m1 '\.gguf$' || true)
    if [ -n "$want_gguf" ]; then
        want=$(basename "$want_gguf")
        have=$(curl -sf -m 5 "http://127.0.0.1:$PORT/props" | "$PY" -c 'import json,sys,os; print(os.path.basename(json.load(sys.stdin).get("model_path","")))' 2>/dev/null)
        if [ "$have" != "$want" ]; then
            if can_fallback; then
                fallback_cloud "$(t "port $PORT is serving ${have:-an unknown model}, not $want" "$PORT 上開的是 ${have:-認不出}，非 $want")"
            else
                say "Not sent: port $PORT is serving ${have:-(unknown)}, this run needs $want ($LABEL). Send again once it is closed." \
                    "不送：$PORT 上開的是 ${have:-（認不出）}，這次要的是 $want（$LABEL）。等它關了再送。"
                exit 1
            fi
        fi
    fi
fi
if [ "$RUNNER" != deepseek ] && ! model_up; then
    # 若本機推論環境變數未設定、執行檔或模型檔不存在，允許退回時立即改用雲端 builder，否則以 exit 2 提示設定
    if [ -n "$LOCAL_CONFIG_MISSING" ]; then
        if can_fallback; then
            fallback_cloud "$(t "local $MODEL not configured ($LOCAL_CONFIG_MISSING)" "未設定本機 $MODEL 路徑（$LOCAL_CONFIG_MISSING）")"
        else
            say "Local $MODEL builder requires $LOCAL_CONFIG_MISSING (or use writer: config with [models.builder] in zhiyi.toml)" \
                "本機 $MODEL 寫手缺少設定（$LOCAL_CONFIG_MISSING）；請補齊環境變數，或改用 writer: config 並在 zhiyi.toml 設定 [models.builder]" >&2
            exit 2
        fi
    fi
fi
if [ "$RUNNER" != deepseek ] && ! model_up; then
    if [ -n "$LLAMA_INKLING_BIN" ] && [ ! -x "$LLAMA_INKLING_BIN" ]; then
        if can_fallback; then
            fallback_cloud "$(t "local llama binary not found or not executable ($LLAMA_INKLING_BIN)" "找不到可執行的本機 llama 執行檔（$LLAMA_INKLING_BIN）")"
        else
            say "Not sent: local llama binary not found or not executable ($LLAMA_INKLING_BIN). Set ZHIYI_LLAMA_BIN or use writer: config" \
                "不送：找不到可執行的本機 llama 執行檔（$LLAMA_INKLING_BIN），請設定 ZHIYI_LLAMA_BIN 或改用 writer: config" >&2
            exit 2
        fi
    fi
fi
if [ "$RUNNER" != deepseek ] && ! model_up; then
    want_gguf=$(printf '%s\n' "${SERVER[@]}" | grep -m1 '\.gguf$' || true)
    if [ -n "$want_gguf" ] && [ ! -f "$want_gguf" ]; then
        if can_fallback; then
            fallback_cloud "$(t "local model file not found ($want_gguf)" "找不到本機模型檔（$want_gguf）")"
        else
            say "Not sent: local model file not found ($want_gguf). Set it in zhiyi.toml or use builder: deepseek" \
                "不送：找不到本機模型檔（$want_gguf），請設定 zhiyi.toml 或改用 builder: deepseek"
            exit 1
        fi
    fi
fi
if [ "$RUNNER" != deepseek ] && ! model_up; then
    busy_reason=""
    if [ "$RUNNER" = gemma4 ]; then
        # gemma4 只用 RTX 2060（GPU 1），只需確認 2060 空閒 VRAM >= 3600 MiB 且負載 < 30%
        if command -v nvidia-smi >/dev/null 2>&1; then
            free_2060=$(nvidia-smi -i 1 --query-gpu=memory.free --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d ' ')
            util_2060=$(nvidia-smi -i 1 --query-gpu=utilization.gpu --format=csv,noheader,nounits 2>/dev/null | head -1 | tr -d ' ')
            if [ "${free_2060:-0}" -lt 3600 ] || [ "${util_2060:-0}" -ge 30 ]; then
                busy_reason=$(t "RTX 2060 in use (free VRAM ${free_2060:-0} MiB, load ${util_2060:-0}%)" \
                                "RTX 2060 使用中（剩餘 VRAM ${free_2060:-0} MiB，負載 ${util_2060:-0}%）")
            fi
        fi
    fi
    if [ -n "$busy_reason" ]; then
        if can_fallback; then
            fallback_cloud "$busy_reason"
        else
            say "Not sent: $busy_reason" "不送：$busy_reason"
            exit 1
        fi
    fi
fi
if [ "$RUNNER" != deepseek ] && ! model_up; then
    note 登記 "  - **$(date '+%Y-%m-%d %H:%M') 登記（harness/judge1.0 送.sh $tag：$name 一個函式送 $LABEL（:$PORT））**：登記時沒有模型佔卡。**借 $BORROW**，一場最多 12 分；跑完這支自己關、在這行後面註明。"
    CUDA_VISIBLE_DEVICES=$CARDS setsid nohup "${SERVER[@]}" > "/tmp/judge1_${MODEL}_$tag.log" 2>&1 &
    server_pid=$!
    started=1
    for _ in $(seq 1 60); do
        sleep 5
        model_up && break
    done
    if ! model_up; then
        kill "$server_pid" 2>/dev/null || true
        started=0
        note 歸還 " **沒開起來，已關**。"
        if can_fallback; then
            fallback_cloud "$(t "$LABEL did not start (see /tmp/judge1_${MODEL}_$tag.log)" "$LABEL 開不起來（詳見 /tmp/judge1_${MODEL}_$tag.log）")"
        else
            say "$LABEL did not start (waited 5 minutes): see /tmp/judge1_${MODEL}_$tag.log" \
                "$LABEL 開不起來（等了 5 分鐘）：看 /tmp/judge1_${MODEL}_$tag.log"
            exit 1
        fi
    fi
fi

fi

status=0
direct_backend="$MODEL"
if [ "$RUNNER" = deepseek ]; then
    # 雲端這條路：不指定後端，讓 builder_direct 讀 zhiyi.toml 的 [models.builder]（command 或 url）；沒設定就報錯（請用 zhiyi models）。
    # （12/10 之前這裡寫死 deepseek，[models.builder] 在 build-unit 永遠不會生效。）紀錄上的模型名也照設定寫。
    direct_backend=""
    slot_label=$(_slot_label)
    [ -n "$slot_label" ] && LABEL="$slot_label"
fi
JUDGE1_DIRECT_BACKEND="$direct_backend" JUDGE1_WRITER="$LABEL" \
    "$PY" -m zhiyi.pipeline.builder_direct "$tag" "$send_prompt" "$cases" "${CHAIN_FRONT:-}" || status=$?

if [ "$started" = 1 ]; then
    kill "$server_pid" 2>/dev/null || true
    for _ in $(seq 1 20); do   # 等它真的關掉、顯卡放出來，下一場才不會看到「別的模型在用」
        kill -0 "$server_pid" 2>/dev/null || break
        sleep 1
    done
    note 歸還 " **跑完，已歸還**（$(date '+%H:%M')，結束碼 $status）。"
fi
# 照總表：這一場不是「全過」，結束碼就不是 0（Builder 跑得完但沒過，也不能回 0）。
passed=true
if ! "$PY" -c 'import sys; from zhiyi.pipeline import passed_functions as H; sys.exit(0 if H.passed(sys.argv[1]) else 1)' "$tag-1"; then
    passed=false
    [ "$status" = 0 ] && status=1
fi
# 記下這一場是哪個函式的，給整支 py 的報告用（harness py <資料夾>）：prompt 檔所在的資料夾就是這支 py 的資料夾。
"$PY" - "$(dirname "$prompt")/場.jsonl" "$name" "$tag-1" "$status" "$passed" "$LABEL" <<'EOF'
import json, sys, time
path, name, run, status, passed, model = sys.argv[1:]
row = {"函式": name, "場": run, "時間": time.strftime("%Y-%m-%d %H:%M"), "全過": passed == "true", "結束碼": int(status), "模型": model}
open(path, "a", encoding="utf-8").write(json.dumps(row, ensure_ascii=False) + "\n")
EOF
if [ "$passed" = true ]; then
    say "This run passed everything. Name: $tag-1 (see the report again: zhiyi report $tag-1)" \
        "這一場全過。名字：$tag-1（再看一次報告：zhiyi report $tag-1）"
else
    say "This run did not pass everything (results in the report above). Name: $tag-1 (see the report again: zhiyi report $tag-1)" \
        "這一場沒有全過（結果在上面的報告）。名字：$tag-1（再看一次報告：zhiyi report $tag-1）"
fi
exit "$status"
}

main "$@"

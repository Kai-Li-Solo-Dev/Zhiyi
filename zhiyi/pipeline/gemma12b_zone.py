"""薄 I/O 外殼：在 harness-zone 隨叫隨開 Gemma 4 12B CPT Layer 1+2（RTX 3060），閒置自動歸還顯存。"""
from __future__ import annotations

import shlex
import subprocess
import time
import urllib.request
from pathlib import Path

from zhiyi import config as zhiyi_config
from zhiyi.config import msg

ZONE_NAME = "gemma12b-arch"
TOUCH_FILE = Path("/tmp/gemma12b_arch_last_used")

# Optional test-override hooks (None = resolve lazily from zhiyi.toml)
PORT: int | None = None
LLAMA_BIN: str | None = None
MODEL_PATH: str | None = None
LORA_PATH: str | None = None
HARNESS_ZONE: str | None = None
MIN_FREE_MIB: int | None = None


def _auditor_slot() -> dict:
    return zhiyi_config.get_slot("auditor")


def get_port() -> int:
    if PORT is not None:
        return int(PORT)
    return int(_auditor_slot().get("port", 8071))


def get_health_url() -> str:
    return f"http://127.0.0.1:{get_port()}/health"


def get_chat_url() -> str:
    return f"http://127.0.0.1:{get_port()}/v1/chat/completions"


def get_llama_bin() -> str:
    if LLAMA_BIN is not None:
        return LLAMA_BIN
    return zhiyi_config.get_tool_path("llama_server", "")


def get_model_path() -> str:
    if MODEL_PATH is not None:
        return MODEL_PATH
    raw = _auditor_slot().get("model_path") or ""
    return str(Path(raw).expanduser()) if raw else ""


def get_lora_path() -> str:
    if LORA_PATH is not None:
        return LORA_PATH
    raw = _auditor_slot().get("lora_path") or ""
    return str(Path(raw).expanduser()) if raw else ""


def get_harness_zone() -> str:
    if HARNESS_ZONE is not None:
        return HARNESS_ZONE
    return zhiyi_config.get_tool_path("harness_zone", "")


def get_min_free_mib() -> int:
    if MIN_FREE_MIB is not None:
        return int(MIN_FREE_MIB)
    return int(_auditor_slot().get("min_free_mib", 8500))


def touch() -> None:
    TOUCH_FILE.write_text(str(int(time.time())), encoding="utf-8")


def _health_ok() -> bool:
    try:
        with urllib.request.urlopen(get_health_url(), timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def _gpu0_free_mib() -> int | None:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--id=0", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            text=True,
            timeout=5,
        ).strip()
        return int(out.splitlines()[0].strip())
    except Exception:
        return None


def missing_parts() -> list[str]:
    """What the local 12B auditor zone needs on this machine and is not there (empty list: all present)."""
    parts = [
        ("[tools] harness_zone", get_harness_zone()),
        ("[tools] llama_server", get_llama_bin()),
        ("[models.auditor] model_path", get_model_path()),
        ("[models.auditor] lora_path", get_lora_path()),
    ]
    return [name for name, path in parts if not path or not Path(path).expanduser().is_file()]


def ensure_server(idle_s: int = 300) -> str:
    touch()
    chat_url = get_chat_url()
    if _health_ok():
        return chat_url
    missing = missing_parts()
    if missing:
        raise ValueError(zhiyi_config.msg(
            "[ENV] No auditor model is set up: [models.auditor] is not configured, so the audit would start the "
            "local Gemma 12B zone, but this machine does not have: " + ", ".join(missing) + ". "
            "Set [models.auditor] in zhiyi.toml (mode = \"cloud\" + url + model, or mode = \"command\"; "
            "see zhiyi.toml.example), then check with: zhiyi doctor",
            "[ENV] 沒有可用的審查模型：zhiyi.toml 沒有設定 [models.auditor]，審查會改開本機 Gemma 12B，"
            "但這台機器缺少：" + "、".join(missing) + "。"
            "請在 zhiyi.toml 設定 [models.auditor]（mode = \"cloud\" + url + model，或 mode = \"command\"；"
            "見 zhiyi.toml.example），再用 zhiyi doctor 檢查",
        ))
    min_free = get_min_free_mib()
    free_mib = _gpu0_free_mib()
    if free_mib is not None and free_mib < min_free:
        raise RuntimeError(msg("GPU_BUSY: the RTX 3060 has only {} MiB free (needs >= {} MiB); not starting the 12B CPT",
                               "GPU_BUSY: RTX 3060 僅剩 {} MiB（需 >= {} MiB），暫不啟動 12B CPT").format(free_mib, min_free))
    llama_bin = get_llama_bin()
    model_path = get_model_path()
    lora_path = get_lora_path()
    harness_zone = get_harness_zone()
    port = get_port()
    inner = (
        f"CUDA_VISIBLE_DEVICES=0 {shlex.quote(llama_bin)} "
        f"-m {shlex.quote(model_path)} --lora {shlex.quote(lora_path)} "
        f"--host 127.0.0.1 --port {port} -c 32768 -ngl 99 -fa on -np 1 --jinja --reasoning-budget 2048 & "
        f"LPID=$!; while kill -0 $LPID 2>/dev/null; do sleep 10; "
        f"LAST=$(cat {shlex.quote(str(TOUCH_FILE))} 2>/dev/null || echo 0); NOW=$(date +%s); "
        f"if [ $((NOW - LAST)) -ge {int(idle_s)} ]; then kill $LPID 2>/dev/null; break; fi; done; "
        f"wait $LPID 2>/dev/null || true"
    )
    subprocess.run(["bash", harness_zone, "run", ZONE_NAME, inner], check=True)
    for _ in range(30):
        time.sleep(1)
        if _health_ok():
            touch()
            return chat_url
    raise RuntimeError(msg("Could not start the local Gemma 4 12B CPT (gemma12b-arch) within 30 seconds",
                           "無法在 30 秒內啟動本機 Gemma 4 12B CPT（gemma12b-arch）"))

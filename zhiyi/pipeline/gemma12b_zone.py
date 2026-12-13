"""薄 I/O 外殼：在 harness-zone 隨叫隨開 Gemma 4 12B CPT Layer 1+2（RTX 3060），閒置自動歸還顯存。"""
from __future__ import annotations

import shlex
import subprocess
import time
import urllib.request
from pathlib import Path


from zhiyi import config as zhiyi_config  # noqa: E402
from zhiyi.config import msg   # noqa: E402

_AUDITOR_SLOT = zhiyi_config.get_slot("auditor")
PORT = int(_AUDITOR_SLOT.get("port", 8071))
HEALTH_URL = f"http://127.0.0.1:{PORT}/health"
CHAT_URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
LLAMA_BIN = zhiyi_config.get_tool_path("llama_server", str(Path.home() / "llama-build" / "inkling-2card" / "build" / "bin" / "llama-server"))
MODEL_PATH = str(Path(_AUDITOR_SLOT.get("model_path") or (Path.home() / "models-scout" / "gemma-4-12B-it-qat-UD-Q4_K_XL.gguf")).expanduser())
LORA_PATH = str(Path(_AUDITOR_SLOT.get("lora_path") or (Path.home() / "history" / "harness" / "歷史CPT" / "pod_loras" / "gemma12b_layer12_lr15e6_ep2.gguf")).expanduser())
HARNESS_ZONE = zhiyi_config.get_tool_path("harness_zone", str(Path.home() / ".local" / "bin" / "harness-zone"))
ZONE_NAME = "gemma12b-arch"
TOUCH_FILE = Path("/tmp/gemma12b_arch_last_used")
MIN_FREE_MIB = int(_AUDITOR_SLOT.get("min_free_mib", 8500))


def touch() -> None:
    TOUCH_FILE.write_text(str(int(time.time())), encoding="utf-8")


def _health_ok() -> bool:
    try:
        with urllib.request.urlopen(HEALTH_URL, timeout=1.5) as r:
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
    """What the local 12B auditor zone needs on this machine and is not there (empty list: all present).
    Named by their setting ([tools] harness_zone / llama_server, [models.auditor] model_path / lora_path):
    the built-in default paths are one developer's machine and mean nothing to anyone else."""
    parts = [("[tools] harness_zone", HARNESS_ZONE), ("[tools] llama_server", LLAMA_BIN),
             ("[models.auditor] model_path", MODEL_PATH), ("[models.auditor] lora_path", LORA_PATH)]
    return [name for name, path in parts if not Path(path).expanduser().is_file()]


def ensure_server(idle_s: int = 300) -> str:
    touch()
    if _health_ok():
        return CHAT_URL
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
    free_mib = _gpu0_free_mib()
    if free_mib is not None and free_mib < MIN_FREE_MIB:
        raise RuntimeError(msg("GPU_BUSY: the RTX 3060 has only {} MiB free (needs >= {} MiB); not starting the 12B CPT",
                               "GPU_BUSY: RTX 3060 僅剩 {} MiB（需 >= {} MiB），暫不啟動 12B CPT").format(free_mib, MIN_FREE_MIB))
    inner = (
        f"CUDA_VISIBLE_DEVICES=0 {shlex.quote(LLAMA_BIN)} "
        f"-m {shlex.quote(MODEL_PATH)} --lora {shlex.quote(LORA_PATH)} "
        f"--host 127.0.0.1 --port {PORT} -c 32768 -ngl 99 -fa on -np 1 --jinja --reasoning-budget 2048 & "
        f"LPID=$!; while kill -0 $LPID 2>/dev/null; do sleep 10; "
        f"LAST=$(cat {shlex.quote(str(TOUCH_FILE))} 2>/dev/null || echo 0); NOW=$(date +%s); "
        f"if [ $((NOW - LAST)) -ge {int(idle_s)} ]; then kill $LPID 2>/dev/null; break; fi; done; "
        f"wait $LPID 2>/dev/null || true"
    )
    subprocess.run(["bash", HARNESS_ZONE, "run", ZONE_NAME, inner], check=True)
    for _ in range(30):
        time.sleep(1)
        if _health_ok():
            touch()
            return CHAT_URL
    raise RuntimeError(msg("Could not start the local Gemma 4 12B CPT (gemma12b-arch) within 30 seconds",
                           "無法在 30 秒內啟動本機 Gemma 4 12B CPT（gemma12b-arch）"))

"""External tool bridges (Layer 2 — System Glue)."""

from typing import Any

from zhiyi.bridges._common import probe_tool
from zhiyi.bridges.zhiyienv_bridge import run_zhiyienv
from zhiyi.bridges.zhiyilink_bridge import run_zhiyilink
from zhiyi.bridges.zhiyimap_bridge import run_zhiyimap

_BRIDGE_BINARIES: tuple[str, ...] = ("zhiyimap", "zhiyilink", "zhiyienv")


def probe_all_bridges() -> dict[str, dict[str, Any]]:
    """Probe PATH installation status for all three external bridge tools."""
    return {name: probe_tool(name) for name in _BRIDGE_BINARIES}


__all__ = [
    "probe_all_bridges",
    "run_zhiyienv",
    "run_zhiyilink",
    "run_zhiyimap",
]

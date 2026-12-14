"""Human-readable terminal output renderer for non---json Zhiyi CLI mode (Layer 2)."""

from typing import Any

_CONFIG_SECTIONS: tuple[str, ...] = (
    "harness", "gates", "budget", "limits", "plugins", "lang", "models",
)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (bool, int, float, str))


def _fmt_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return '""' if value == "" else value
    return str(value)


def _format_inline_list(items: list[Any]) -> str | None:
    if not items:
        return "[]"
    if len(items) > 6 or not all(_is_scalar(x) for x in items):
        return None
    joined = ", ".join(_fmt_scalar(x) for x in items)
    return f"[{joined}]" if len(joined) <= 72 else None


def _render_entry(head: str, val: Any, indent: int, lines: list[str]) -> None:
    if _is_scalar(val):
        lines.append(f"{head} {_fmt_scalar(val)}")
    elif isinstance(val, dict):
        if not val:
            lines.append(f"{head} {{}}")
        else:
            lines.append(head)
            _render_mapping(val, indent + 1, lines)
    elif isinstance(val, list):
        inline = _format_inline_list(val)
        if inline is not None:
            lines.append(f"{head} {inline}")
        else:
            lines.append(head)
            _render_list(val, indent + 1, lines)
    else:
        lines.append(f"{head} {val}")


def _render_mapping(mapping: dict[str, Any], indent: int, lines: list[str]) -> None:
    pad = "  " * indent
    for key, val in mapping.items():
        _render_entry(f"{pad}{key}:", val, indent, lines)


def _render_list(items: list[Any], indent: int, lines: list[str]) -> None:
    pad = "  " * indent
    for item in items:
        if isinstance(item, dict) and item:
            pairs = list(item.items())
            _render_entry(f"{pad}- {pairs[0][0]}:", pairs[0][1], indent + 1, lines)
            if len(pairs) > 1:
                _render_mapping(dict(pairs[1:]), indent + 1, lines)
        else:
            _render_entry(f"{pad}-", item, indent, lines)


def _flatten_section(mapping: dict[str, Any], prefix: str = "") -> list[tuple[str, Any]]:
    rows: list[tuple[str, Any]] = []
    for key, val in mapping.items():
        rel = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(val, dict) and val:
            rows.extend(_flatten_section(val, rel))
        else:
            rows.append((rel, val))
    return rows


def _render_config_data(data: dict[str, Any], lines: list[str]) -> None:
    toml_state = "found" if data.get("toml_exists") else "not found (using defaults)"
    lines.append(f"zhiyi.toml: {toml_state}")
    cfg, sources = data.get("config", {}), data.get("sources", {})
    ordered = [s for s in _CONFIG_SECTIONS if s in cfg]
    ordered.extend(k for k in sorted(cfg) if k not in ordered)
    for section in ordered:
        lines.append(f"[{section}]")
        sec_val = cfg[section]
        if not isinstance(sec_val, dict) or not sec_val:
            lines.append("  (none)")
            continue
        for rel_key, val in _flatten_section(sec_val):
            src = sources.get(f"{section}.{rel_key}")
            src_tag = f"  ({src})" if src else ""
            if isinstance(val, list):
                inline = _format_inline_list(val)
                val_str = inline if inline is not None else f"[{len(val)} items]"
            else:
                val_str = "{}" if isinstance(val, dict) else _fmt_scalar(val)
            lines.append(f"  {rel_key} = {val_str}{src_tag}")


def render_human_output(command: str, payload: dict[str, Any], exit_code: int) -> str:
    """Render clean multi-line human-readable terminal output for non---json mode."""
    tag = "OK" if exit_code == 0 else "FAIL"
    lines: list[str] = [f"[{tag}] {command} (exit={exit_code})"]
    if payload.get("error"):
        lines.append(f"Error: {payload['error']}")
    if payload.get("summary"):
        lines.append(f"Summary: {payload['summary']}")
    data = payload.get("data")
    if command == "config" and isinstance(data, dict) and "config" in data and "sources" in data:
        _render_config_data(data, lines)
    elif isinstance(data, dict) and data:
        _render_mapping(data, 0, lines)
    elif isinstance(data, list) and data:
        _render_list(data, 0, lines)
    return "\n".join(lines)

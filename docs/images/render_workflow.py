#!/usr/bin/env python3
"""Generate animated workflow GIFs (EN & zh-TW) for Zhiyi docs."""

import math
import os
import subprocess
import tempfile
from pathlib import Path

W, H = 920, 342

# Box geometry: 4 horizontal boxes
BOX_Y = 66
BOX_H = 84
BOX_W = 176
BOX_XS = [40, 260, 480, 700]
BOX_CX = [x + BOX_W / 2 for x in BOX_XS]  # 128, 348, 568, 788
BOX_CY = BOX_Y + BOX_H / 2  # 108
BOX_BOTTOM = BOX_Y + BOX_H  # 150

COLORS = {
    "proto": {"fill": "#fffbeb", "stroke": "#d97706", "badge": "#d97706", "title": "#92400e", "sub": "#b45309"},
    "map":   {"fill": "#eef2ff", "stroke": "#4f46e5", "badge": "#4f46e5", "title": "#312e81", "sub": "#4338ca"},
    "zhiyi": {"fill": "#f0fdfa", "stroke": "#0d9488", "badge": "#0d9488", "title": "#134e4a", "sub": "#0f766e"},
    "v1":    {"fill": "#ecfdf5", "stroke": "#059669", "badge": "#059669", "title": "#065f46", "sub": "#047857"},
}
NODE_KEYS = ["proto", "map", "zhiyi", "v1"]

INACTIVE = {"fill": "#f8fafc", "stroke": "#cbd5e1", "badge": "#94a3b8", "title": "#64748b", "sub": "#94a3b8"}

TEXTS = {
    "en": {
        "font": "Noto Sans, DejaVu Sans, sans-serif",
        "header": "How Zhiyi fits in the loop",
        "nodes": [
            ("1", "Prototype", "Try ideas fast"),
            ("2", "Structure Map", "Stop · cut units"),
            ("3", "Zhiyi", "KP1–KP4 rebuild"),
            ("4", "First Version", "Use · find gaps"),
        ],
        "loop_small": "Small fix / feature → update map",
        "loop_big": "Big change / prototype fix → test in prototype, then map again",
        "captions": {
            "step1": "1. Build a rough prototype first — find out what you actually need.",
            "arr12": "Prototype works → stop, bring what you learned into the map.",
            "step2": "2. Write structure_map.md + specs — decide boundaries before code.",
            "arr23": "Map agreed → hand each unit to Zhiyi (don't copy prototype code).",
            "step3": "3. Zhiyi rebuilds unit by unit through KP1–KP4 fail-closed gates.",
            "arr34": "All units verified → assemble your clean first version.",
            "step4": "4. Use v1 with real inputs — gaps and new ideas show up here.",
            "loop_small": "Small fix? Trace to one unit → update map → Zhiyi rebuilds only that unit.",
            "loop_big": "Big change? Try the fix in a prototype first → update map → rebuild again.",
            "overview": "Repeat: you maintain the map; Zhiyi rebuilds the code.",
        },
    },
    "zh-TW": {
        "font": "Noto Sans CJK TC, Noto Sans, sans-serif",
        "header": "Zhiyi 在開發循環中的位置",
        "nodes": [
            ("1", "原型", "快速試清楚需求"),
            ("2", "結構圖", "停下來切邊界"),
            ("3", "Zhiyi 產線", "KP1–KP4 重建"),
            ("4", "第一版（v1）", "上線實測找問題"),
        ],
        "loop_small": "小修／加功能 → 改結構圖重建該單元",
        "loop_big": "大改／原型試修 → 回原型試改，再進結構圖重走",
        "captions": {
            "step1": "1. 先用習慣的方式做粗糙原型——弄清楚到底要做什麼。",
            "arr12": "原型能跑了 → 停下來，把學到的邊界與案例帶進結構圖。",
            "step2": "2. 寫 structure_map.md 與 spec——先定好切分，不搬原型程式碼。",
            "arr23": "結構圖講定 → 交給 Zhiyi 逐單元重建。",
            "step3": "3. Zhiyi 讓每個單元走過 KP1–KP4 失敗即停關卡。",
            "arr34": "單元驗證完成 → 組裝出乾淨的第一版（v1）。",
            "step4": "4. 拿真實輸入使用 v1——缺口、bug 與新想法會在這裡浮現。",
            "loop_small": "小修／加功能？定位到單一單元 → 改結構圖 → Zhiyi 只重建那一塊。",
            "loop_big": "大改或方向不明？先回原型試修 → 再更新結構圖 → 交給 Zhiyi 重建。",
            "overview": "持續循環：你維護結構圖，Zhiyi 負責重建程式碼。",
        },
    },
}


def poly_point(pts, t):
    """Interpolate point along a polyline for t in [0, 1]."""
    segs = []
    total = 0.0
    for i in range(len(pts) - 1):
        dx = pts[i + 1][0] - pts[i][0]
        dy = pts[i + 1][1] - pts[i][1]
        d = math.hypot(dx, dy)
        segs.append((pts[i], pts[i + 1], d))
        total += d
    target = max(0.0, min(1.0, t)) * total
    acc = 0.0
    for p0, p1, d in segs:
        if acc + d >= target or d == 0:
            local = (target - acc) / d if d > 0 else 0.0
            return (p0[0] + (p1[0] - p0[0]) * local, p0[1] + (p1[1] - p0[1]) * local)
        acc += d
    return pts[-1]


# Path definitions for travelling dots
FWD_PATHS = [
    [(BOX_XS[0] + BOX_W, BOX_CY), (BOX_XS[1] - 4, BOX_CY)],
    [(BOX_XS[1] + BOX_W, BOX_CY), (BOX_XS[2] - 4, BOX_CY)],
    [(BOX_XS[2] + BOX_W, BOX_CY), (BOX_XS[3] - 4, BOX_CY)],
]

# Inner loop: Box 4 (x=762) -> y=200 -> Box 2 (x=348) -> up into Box 2 bottom
SMALL_LOOP_PTS = [(762, BOX_BOTTOM), (762, 200), (348, 200), (348, BOX_BOTTOM + 4)]
# Outer loop: Box 4 (x=814) -> y=252 -> Box 1 (x=128) -> up into Box 1 bottom
BIG_LOOP_PTS = [(814, BOX_BOTTOM), (814, 252), (128, 252), (128, BOX_BOTTOM + 4)]


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_svg(
    lang: str,
    active_nodes: set[int],
    active_fwd: set[int],
    active_small_loop: bool,
    active_big_loop: bool,
    dot_pos: tuple[float, float] | None,
    dot_color: str,
    caption_key: str,
    step_idx: int,
    overview: bool = False,
) -> str:
    t = TEXTS[lang]
    font = t["font"]

    # Build marker definitions
    markers = """
    <marker id="arr-muted" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#cbd5e1"/>
    </marker>
    <marker id="arr-proto" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#d97706"/>
    </marker>
    <marker id="arr-map" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#4f46e5"/>
    </marker>
    <marker id="arr-zhiyi" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#0d9488"/>
    </marker>
    <marker id="arr-v1" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 1 1.5 L 8.5 5 L 1 8.5 z" fill="#059669"/>
    </marker>
    """

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
        "<defs>",
        markers,
        """<filter id="glow" x="-40%" y="-40%" width="180%" height="180%">
             <feGaussianBlur stdDeviation="3" result="blur"/>
             <feMerge><feMergeNode in="blur"/><feMergeNode in="SourceGraphic"/></feMerge>
           </filter>""",
        "</defs>",
        # Card background
        f'<rect x="1" y="1" width="{W-2}" height="{H-2}" rx="14" fill="#ffffff" stroke="#e2e8f0" stroke-width="1.5"/>',
        # Header
        f'<text x="40" y="36" font-family="{font}" font-size="13" font-weight="600" fill="#475569">{esc(t["header"])}</text>',
    ]

    # Step indicator dots (6 steps: 1, 2, 3, 4, small-loop, big-loop)
    dot_colors = ["#d97706", "#4f46e5", "#0d9488", "#059669", "#4f46e5", "#d97706"]
    for i in range(6):
        cx = W - 40 - (5 - i) * 16
        cy = 32
        if overview or i == step_idx:
            c = dot_colors[i]
            r = 4.5 if i == step_idx and not overview else 3.8
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{c}"/>')
        else:
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="#e2e8f0"/>')

    # Forward arrows between boxes
    fwd_marker = ["arr-proto", "arr-map", "arr-zhiyi"]
    fwd_stroke_col = ["#d97706", "#4f46e5", "#0d9488"]
    for i in range(3):
        x1 = BOX_XS[i] + BOX_W + 2
        x2 = BOX_XS[i + 1] - 6
        is_act = (i in active_fwd) or overview
        stroke = fwd_stroke_col[i] if is_act else "#cbd5e1"
        sw = 2.8 if (i in active_fwd) else (2.0 if overview else 1.8)
        mk = fwd_marker[i] if is_act else "arr-muted"
        parts.append(
            f'<line x1="{x1}" y1="{BOX_CY}" x2="{x2}" y2="{BOX_CY}" '
            f'stroke="{stroke}" stroke-width="{sw}" marker-end="url(#{mk})"/>'
        )

    # Inner return path (Small fix: Box 4 -> Box 2)
    sm_act = active_small_loop or overview
    sm_stroke = "#4f46e5" if sm_act else "#cbd5e1"
    sm_sw = 2.8 if active_small_loop else (1.8 if overview else 1.6)
    sm_dash = "" if active_small_loop else 'stroke-dasharray="6 4"'
    sm_mk = "arr-map" if sm_act else "arr-muted"
    sm_d = f"M 762 {BOX_BOTTOM+2} L 762 188 Q 762 200 750 200 L 360 200 Q 348 200 348 188 L 348 {BOX_BOTTOM+7}"
    parts.append(
        f'<path d="{sm_d}" fill="none" stroke="{sm_stroke}" stroke-width="{sm_sw}" {sm_dash} marker-end="url(#{sm_mk})"/>'
    )
    # Small loop pill label
    sm_label = esc(t["loop_small"])
    sm_pill_w = 270 if lang == "en" else 264
    sm_pill_x = 555 - sm_pill_w / 2
    sm_pill_fill = "#eef2ff" if active_small_loop else "#ffffff"
    sm_pill_stroke = "#4f46e5" if active_small_loop else ("#c7d2fe" if overview else "#e2e8f0")
    sm_text_col = "#312e81" if sm_act else "#94a3b8"
    parts.append(
        f'<rect x="{sm_pill_x}" y="187" width="{sm_pill_w}" height="26" rx="13" '
        f'fill="{sm_pill_fill}" stroke="{sm_pill_stroke}" stroke-width="1.2"/>'
    )
    parts.append(
        f'<text x="555" y="204" text-anchor="middle" font-family="{font}" font-size="12" '
        f'font-weight="{"600" if active_small_loop else "500"}" fill="{sm_text_col}">{sm_label}</text>'
    )

    # Outer return path (Big change / prototype fix: Box 4 -> Box 1)
    bg_act = active_big_loop or overview
    bg_stroke = "#d97706" if bg_act else "#cbd5e1"
    bg_sw = 2.8 if active_big_loop else (1.8 if overview else 1.6)
    bg_dash = "" if active_big_loop else 'stroke-dasharray="6 4"'
    bg_mk = "arr-proto" if bg_act else "arr-muted"
    bg_d = f"M 814 {BOX_BOTTOM+2} L 814 240 Q 814 252 802 252 L 140 252 Q 128 252 128 240 L 128 {BOX_BOTTOM+7}"
    parts.append(
        f'<path d="{bg_d}" fill="none" stroke="{bg_stroke}" stroke-width="{bg_sw}" {bg_dash} marker-end="url(#{bg_mk})"/>'
    )
    # Big loop pill label
    bg_label = esc(t["loop_big"])
    bg_pill_w = 430 if lang == "en" else 348
    bg_pill_x = 471 - bg_pill_w / 2
    bg_pill_fill = "#fffbeb" if active_big_loop else "#ffffff"
    bg_pill_stroke = "#d97706" if active_big_loop else ("#fde68a" if overview else "#e2e8f0")
    bg_text_col = "#92400e" if bg_act else "#94a3b8"
    parts.append(
        f'<rect x="{bg_pill_x}" y="239" width="{bg_pill_w}" height="26" rx="13" '
        f'fill="{bg_pill_fill}" stroke="{bg_pill_stroke}" stroke-width="1.2"/>'
    )
    parts.append(
        f'<text x="471" y="256" text-anchor="middle" font-family="{font}" font-size="12" '
        f'font-weight="{"600" if active_big_loop else "500"}" fill="{bg_text_col}">{bg_label}</text>'
    )

    # 4 main nodes
    for i, (num, title, sub) in enumerate(t["nodes"]):
        x = BOX_XS[i]
        is_act = (i in active_nodes) or overview
        c = COLORS[NODE_KEYS[i]] if is_act else INACTIVE
        sw = 2.4 if (i in active_nodes) else (1.8 if overview else 1.4)
        # Subtle highlight halo for actively focused node
        if i in active_nodes:
            parts.append(
                f'<rect x="{x-3}" y="{BOX_Y-3}" width="{BOX_W+6}" height="{BOX_H+6}" rx="15" '
                f'fill="none" stroke="{c["stroke"]}" stroke-opacity="0.22" stroke-width="4"/>'
            )
        parts.append(
            f'<rect x="{x}" y="{BOX_Y}" width="{BOX_W}" height="{BOX_H}" rx="12" '
            f'fill="{c["fill"]}" stroke="{c["stroke"]}" stroke-width="{sw}"/>'
        )
        # Number badge
        parts.append(f'<circle cx="{x + 22}" cy="{BOX_Y + 24}" r="11" fill="{c["badge"]}"/>')
        parts.append(
            f'<text x="{x + 22}" y="{BOX_Y + 28.5}" text-anchor="middle" font-family="{font}" '
            f'font-size="12" font-weight="700" fill="#ffffff">{num}</text>'
        )
        # Title
        parts.append(
            f'<text x="{x + 41}" y="{BOX_Y + 29}" font-family="{font}" '
            f'font-size="15.5" font-weight="700" fill="{c["title"]}">{esc(title)}</text>'
        )
        # Subtitle
        parts.append(
            f'<text x="{x + 18}" y="{BOX_Y + 60}" font-family="{font}" '
            f'font-size="12.5" font-weight="500" fill="{c["sub"]}">{esc(sub)}</text>'
        )

    # Travelling pulse dot
    if dot_pos is not None:
        dx, dy = dot_pos
        parts.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="10" fill="{dot_color}" fill-opacity="0.22"/>')
        parts.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="5.5" fill="{dot_color}" filter="url(#glow)"/>')
        parts.append(f'<circle cx="{dx:.1f}" cy="{dy:.1f}" r="2.2" fill="#ffffff"/>')

    # Bottom caption strip
    parts.append(
        f'<rect x="40" y="286" width="{W-80}" height="36" rx="8" fill="#f8fafc" stroke="#e2e8f0" stroke-width="1"/>'
    )
    cap_text = esc(t["captions"][caption_key])
    parts.append(
        f'<text x="{W/2}" y="309" text-anchor="middle" font-family="{font}" '
        f'font-size="13.5" font-weight="600" fill="#1e293b">{cap_text}</text>'
    )

    parts.append("</svg>")
    return "\n".join(parts)


def build_timeline():
    """Return list of (frame_kwargs, delay_cs) where delay_cs is centiseconds (1/100 s)."""
    frames = []

    def add_hold(kwargs, cs):
        frames.append((kwargs, cs))

    def add_travel(pts, color, base_kwargs, steps=6, step_cs=8):
        for s in range(steps):
            frac = (s + 0.5) / steps
            kw = dict(base_kwargs)
            kw["dot_pos"] = poly_point(pts, frac)
            kw["dot_color"] = color
            frames.append((kw, step_cs))

    # Beat 1: Prototype
    add_hold(dict(active_nodes={0}, active_fwd=set(), active_small_loop=False, active_big_loop=False,
                  dot_pos=None, dot_color="#d97706", caption_key="step1", step_idx=0), 150)
    add_travel(FWD_PATHS[0], "#d97706",
               dict(active_nodes={0}, active_fwd={0}, active_small_loop=False, active_big_loop=False,
                    caption_key="arr12", step_idx=0), steps=5, step_cs=9)

    # Beat 2: Structure Map
    add_hold(dict(active_nodes={1}, active_fwd=set(), active_small_loop=False, active_big_loop=False,
                  dot_pos=None, dot_color="#4f46e5", caption_key="step2", step_idx=1), 150)
    add_travel(FWD_PATHS[1], "#4f46e5",
               dict(active_nodes={1}, active_fwd={1}, active_small_loop=False, active_big_loop=False,
                    caption_key="arr23", step_idx=1), steps=5, step_cs=9)

    # Beat 3: Zhiyi
    add_hold(dict(active_nodes={2}, active_fwd=set(), active_small_loop=False, active_big_loop=False,
                  dot_pos=None, dot_color="#0d9488", caption_key="step3", step_idx=2), 150)
    add_travel(FWD_PATHS[2], "#0d9488",
               dict(active_nodes={2}, active_fwd={2}, active_small_loop=False, active_big_loop=False,
                    caption_key="arr34", step_idx=2), steps=5, step_cs=9)

    # Beat 4: First Version
    add_hold(dict(active_nodes={3}, active_fwd=set(), active_small_loop=False, active_big_loop=False,
                  dot_pos=None, dot_color="#059669", caption_key="step4", step_idx=3), 150)

    # Beat 5: Small fix loop (4 -> 2 -> 3)
    add_travel(SMALL_LOOP_PTS, "#4f46e5",
               dict(active_nodes={3, 1}, active_fwd=set(), active_small_loop=True, active_big_loop=False,
                    caption_key="loop_small", step_idx=4), steps=9, step_cs=8)
    add_travel(FWD_PATHS[1], "#4f46e5",
               dict(active_nodes={1, 2}, active_fwd={1}, active_small_loop=True, active_big_loop=False,
                    caption_key="loop_small", step_idx=4), steps=4, step_cs=9)
    add_hold(dict(active_nodes={1, 2}, active_fwd={1}, active_small_loop=True, active_big_loop=False,
                  dot_pos=None, dot_color="#4f46e5", caption_key="loop_small", step_idx=4), 100)

    # Beat 6: Big change / prototype fix loop (4 -> 1 -> 2 -> 3)
    add_travel(BIG_LOOP_PTS, "#d97706",
               dict(active_nodes={3, 0}, active_fwd=set(), active_small_loop=False, active_big_loop=True,
                    caption_key="loop_big", step_idx=5), steps=12, step_cs=8)
    add_travel(FWD_PATHS[0], "#d97706",
               dict(active_nodes={0, 1}, active_fwd={0}, active_small_loop=False, active_big_loop=True,
                    caption_key="loop_big", step_idx=5), steps=4, step_cs=8)
    add_travel(FWD_PATHS[1], "#4f46e5",
               dict(active_nodes={1, 2}, active_fwd={0, 1}, active_small_loop=False, active_big_loop=True,
                    caption_key="loop_big", step_idx=5), steps=4, step_cs=8)
    add_hold(dict(active_nodes={0, 1, 2}, active_fwd={0, 1}, active_small_loop=False, active_big_loop=True,
                  dot_pos=None, dot_color="#d97706", caption_key="loop_big", step_idx=5), 110)

    # Overview hold
    add_hold(dict(active_nodes=set(), active_fwd=set(), active_small_loop=False, active_big_loop=False,
                  dot_pos=None, dot_color="#0d9488", caption_key="overview", step_idx=0, overview=True), 200)

    return frames


def generate_gif(lang: str, out_path: Path, sample_png_dir: Path | None = None):
    timeline = build_timeline()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        magick_args = ["magick", "-dispose", "none"]
        for idx, (kw, delay_cs) in enumerate(timeline):
            svg_text = render_svg(lang=lang, **kw)
            svg_file = tmp_dir / f"f_{idx:03d}.svg"
            png_file = tmp_dir / f"f_{idx:03d}.png"
            svg_file.write_text(svg_text, encoding="utf-8")
            subprocess.run(
                ["rsvg-convert", "-w", str(W), "-h", str(H), str(svg_file), "-o", str(png_file)],
                check=True,
            )
            if sample_png_dir is not None and idx in (0, 6, 12, 24, 42, len(timeline) - 1):
                sample_png_dir.mkdir(parents=True, exist_ok=True)
                (sample_png_dir / f"{lang}_frame_{idx:03d}.png").write_bytes(png_file.read_bytes())
            magick_args += ["-delay", str(delay_cs), str(png_file)]
        magick_args += ["-loop", "0", "-layers", "Optimize", str(out_path)]
        subprocess.run(magick_args, check=True)
    size_kb = out_path.stat().st_size / 1024
    print(f"Generated {out_path} ({len(timeline)} frames, {size_kb:.1f} KB)")


if __name__ == "__main__":
    out_dir = Path(os.environ.get("OUT_DIR", "."))
    out_dir.mkdir(parents=True, exist_ok=True)
    sample_dir = Path(os.environ["SAMPLE_DIR"]) if "SAMPLE_DIR" in os.environ else None
    for lang in ("en", "zh-TW"):
        generate_gif(lang, out_dir / f"workflow.{lang}.gif", sample_dir)

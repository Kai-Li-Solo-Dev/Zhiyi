#!/usr/bin/env python3
"""Generate big, mobile-friendly step-by-step animated pipeline GIFs (EN & zh-TW).

Usage:
    python3 docs/images/render_pipeline.py
Requires:
    rsvg-convert (librsvg), magick (ImageMagick)
"""

from __future__ import annotations

import pathlib
import subprocess
import tempfile
from xml.sax.saxutils import escape

OUT_DIR = pathlib.Path(__file__).resolve().parent
W, H = 760, 440

THEMES = {
    "role": {
        "bg": "#EEF2FF",
        "border": "#4F46E5",
        "pill_bg": "#4F46E5",
        "pill_fg": "#FFFFFF",
        "title": "#1E1B4B",
        "body": "#312E81",
        "sub": "#4338CA",
    },
    "gate": {
        "bg": "#FEF2F2",
        "border": "#DC2626",
        "pill_bg": "#DC2626",
        "pill_fg": "#FFFFFF",
        "title": "#7F1D1D",
        "body": "#991B1B",
        "sub": "#B91C1C",
    },
    "done": {
        "bg": "#ECFDF5",
        "border": "#059669",
        "pill_bg": "#059669",
        "pill_fg": "#FFFFFF",
        "title": "#064E3B",
        "body": "#065F46",
        "sub": "#047857",
    },
}

DATA = {
    "en": {
        "font": "'Liberation Sans', 'Noto Sans', sans-serif",
        "mono": "'Liberation Mono', 'Noto Sans Mono CJK TC', monospace",
        "header": "How Zhiyi Pipeline Works",
        "stepper": ["Map", "KP1", "Arch", "KP2", "Build", "KP3", "KP4", "Unit"],
        "steps": [
            {
                "kind": "role",
                "badge": "STEP 1 · UPSTREAM",
                "title": "You + Maintainer Agent",
                "desc": "Agree on structure_map.md and spec.md before any code exists.",
                "opt": "Optional: zhiyi gate map (Overall Auditor · BLOCK returns here)",
                "pass_txt": "Next → KP1 Prep Check",
                "fail_txt": "",
                "footer": "You decide boundaries and press stop when the AI drifts.",
            },
            {
                "kind": "gate",
                "badge": "GATE KP1 · FAIL-CLOSED",
                "title": "KP1 · Prep Check",
                "desc": "Checks that the structure map and specs are complete and consistent.",
                "opt": "",
                "pass_txt": "PASS → Architect",
                "fail_txt": "FAIL → Back to You + Maintainer",
                "footer": "Catches missing boundaries before any model writes code.",
            },
            {
                "kind": "role",
                "badge": "STEP 2 · DESIGN",
                "title": "Architect",
                "desc": "Turns the agreed spec into a clean unit design and test cases.",
                "opt": "Separate model call · no Builder bias",
                "pass_txt": "Next → KP2 Design + Cold Audit",
                "fail_txt": "",
                "footer": "Tests are written before implementation begins.",
            },
            {
                "kind": "gate",
                "badge": "GATE KP2 · FAIL-CLOSED",
                "title": "KP2 · Design Check + Cold Audit",
                "desc": "Stateless Auditor reviews design & tests with zero chat history.",
                "opt": "",
                "pass_txt": "PASS → Builder",
                "fail_txt": "FAIL → Back to You + Maintainer",
                "footer": "No shared conversation history prevents quiet rubber-stamping.",
            },
            {
                "kind": "role",
                "badge": "STEP 3 · IMPLEMENT",
                "title": "Builder",
                "desc": "Writes one function at a time — never sees the grading tests.",
                "opt": "Blind to tests · keeps code small and faithful to the spec",
                "pass_txt": "Next → KP3 Sandbox Tests",
                "fail_txt": "",
                "footer": "Separation of powers: Builder cannot game tests it cannot read.",
            },
            {
                "kind": "gate",
                "badge": "GATE KP3 · FAIL-CLOSED",
                "title": "KP3 · Sandbox Tests",
                "desc": "Runs all tests and complexity caps inside an isolated bwrap sandbox.",
                "opt": "",
                "pass_txt": "PASS → KP4 Assemble + Guard",
                "fail_txt": "FAIL → Back to Architect (fix upstream)",
                "footer": "Failures route upstream instead of patching symptoms by hand.",
            },
            {
                "kind": "gate",
                "badge": "GATE KP4 · FAIL-CLOSED",
                "title": "KP4 · Assemble + Git Guard",
                "desc": "Packages the verified unit and enforces product_guard & scope rules.",
                "opt": "",
                "pass_txt": "PASS → Verified Unit",
                "fail_txt": "FAIL → Blocks unverified edits",
                "footer": "Unverified code cannot slip into the repository.",
            },
            {
                "kind": "done",
                "badge": "DONE · VERIFIED OUTPUT",
                "title": "Verified Unit → Pull Request",
                "desc": "Low-complexity, replaceable unit ready for human review.",
                "opt": "Optional before PR: zhiyi gate diff (FAIL returns to You)",
                "pass_txt": "Ship or delete & rebuild from the map anytime",
                "fail_txt": "",
                "footer": "You maintain the map; Zhiyi rebuilds the code.",
            },
        ],
    },
    "zh-TW": {
        "font": "'Noto Sans CJK TC', 'Liberation Sans', sans-serif",
        "mono": "'Noto Sans Mono CJK TC', 'Liberation Mono', monospace",
        "header": "Zhiyi 產線運作流程",
        "stepper": ["結構圖", "KP1", "設計", "KP2", "實作", "KP3", "KP4", "交付"],
        "steps": [
            {
                "kind": "role",
                "badge": "步驟 1 · 上游定界",
                "title": "你 + Maintainer 代理",
                "desc": "在任何程式碼出現前，先講定 structure_map.md 與 spec.md。",
                "opt": "選用：zhiyi gate map（Overall Auditor，遇 BLOCK 退回此處）",
                "pass_txt": "下一步 → KP1 準備檢查",
                "fail_txt": "",
                "footer": "由你決定邊界；AI 偏離時隨時喊停。",
            },
            {
                "kind": "gate",
                "badge": "關卡 KP1 · 失敗即停",
                "title": "KP1 · 準備檢查",
                "desc": "檢查結構圖與規格是否完整、一致，沒有遺漏邊界。",
                "opt": "",
                "pass_txt": "通過 → Architect",
                "fail_txt": "失敗 → 退回「你 + Maintainer」",
                "footer": "在模型動手寫程式前，先攔下模糊規格。",
            },
            {
                "kind": "role",
                "badge": "步驟 2 · 設計與測試",
                "title": "Architect",
                "desc": "把講定的規格轉成乾淨的單元設計與測試案例。",
                "opt": "獨立模型呼叫 · 與 Builder 權責分離",
                "pass_txt": "下一步 → KP2 設計檢查 + 冷審核",
                "fail_txt": "",
                "footer": "測試先於實作完成，避免寫完才補測。",
            },
            {
                "kind": "gate",
                "badge": "關卡 KP2 · 失敗即停",
                "title": "KP2 · 設計檢查 + 冷審核",
                "desc": "無對話紀錄的 Auditor 獨立審查設計與測試案例。",
                "opt": "",
                "pass_txt": "通過 → Builder",
                "fail_txt": "失敗 → 退回「你 + Maintainer」",
                "footer": "不共享對話歷史，防止 AI 自己幫自己放行。",
            },
            {
                "kind": "role",
                "badge": "步驟 3 · 盲寫實作",
                "title": "Builder",
                "desc": "一次只寫一個函式，而且完全看不到評分用的測試。",
                "opt": "看不到測試 · 保持實作精簡、忠於規格",
                "pass_txt": "下一步 → KP3 沙箱跑測試",
                "fail_txt": "",
                "footer": "角色分權：Builder 無法針對測試作弊。",
            },
            {
                "kind": "gate",
                "badge": "關卡 KP3 · 失敗即停",
                "title": "KP3 · 沙箱跑測試",
                "desc": "在 bwrap 隔離沙箱中執行全部測試與複雜度上限檢查。",
                "opt": "",
                "pass_txt": "通過 → KP4 組裝 + Git 防護",
                "fail_txt": "失敗 → 退回 Architect（往上游修）",
                "footer": "沒過就往上游修設計或規格，不手動補洞。",
            },
            {
                "kind": "gate",
                "badge": "關卡 KP4 · 失敗即停",
                "title": "KP4 · 組裝 + Git 防護",
                "desc": "組裝驗證完成的單元，並執行 product_guard 與 scope 邊界防護。",
                "opt": "",
                "pass_txt": "通過 → 驗證完成的單元",
                "fail_txt": "失敗 → 擋下未驗證的修改",
                "footer": "未通過驗證的程式碼進不了儲存庫。",
            },
            {
                "kind": "done",
                "badge": "完成 · 驗證產出",
                "title": "驗證完成的單元 → Pull Request",
                "desc": "低複雜度、隨時可重建的乾淨單元，交付人類審查。",
                "opt": "開 PR 前選用：zhiyi gate diff（遇 FAIL 退回給你）",
                "pass_txt": "隨時可從結構圖刪掉重建",
                "fail_txt": "",
                "footer": "你維護結構圖，Zhiyi 負責重建程式碼。",
            },
        ],
    },
}


def build_frame_svg(lang: str, step_idx: int) -> str:
    d = DATA[lang]
    s = d["steps"][step_idx]
    th = THEMES[s["kind"]]
    f = d["font"]
    m = d["mono"]
    e = escape
    total = len(d["steps"])

    # Stepper strip (8 pills across x=32..728)
    stepper_svg = []
    pill_w = 74
    gap = 14
    start_x = 34
    y_step = 68
    for i, label in enumerate(d["stepper"]):
        px = start_x + i * (pill_w + gap)
        if i == step_idx:
            fill, stroke, txt = th["pill_bg"], th["pill_bg"], "#FFFFFF"
            fw = "700"
        elif i < step_idx:
            fill, stroke, txt = "#E2E8F0", "#94A3B8", "#334155"
            fw = "600"
        else:
            fill, stroke, txt = "#F8FAFC", "#CBD5E1", "#94A3B8"
            fw = "600"
        stepper_svg.append(
            f'<rect x="{px}" y="{y_step}" width="{pill_w}" height="30" rx="15" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="1.5"/>'
            f'<text x="{px + pill_w / 2:.1f}" y="{y_step + 20}" text-anchor="middle" '
            f'font-family="{f}" font-size="13" font-weight="{fw}" fill="{txt}">{e(label)}</text>'
        )
        if i < total - 1:
            ax1 = px + pill_w + 2
            ax2 = px + pill_w + gap - 2
            ac = "#475569" if i < step_idx else "#CBD5E1"
            stepper_svg.append(
                f'<line x1="{ax1}" y1="{y_step + 15}" x2="{ax2}" y2="{y_step + 15}" '
                f'stroke="{ac}" stroke-width="2"/>'
            )

    # Optional note pill inside card
    opt_svg = ""
    if s["opt"]:
        opt_svg = (
            f'<rect x="58" y="236" width="644" height="36" rx="8" '
            f'fill="#FFFBEB" stroke="#D97706" stroke-width="1.4" stroke-dasharray="5 3"/>'
            f'<text x="74" y="259" font-family="{f}" font-size="14" font-weight="600" '
            f'fill="#92400E">{e(s["opt"])}</text>'
        )

    # Outcome pills (Pass & Fail)
    y_out = 290 if s["opt"] else 258
    if s["fail_txt"]:
        outcome_svg = (
            f'<rect x="58" y="{y_out}" width="312" height="44" rx="10" fill="#ECFDF5" stroke="#059669" stroke-width="1.6"/>'
            f'<text x="214" y="{y_out + 27}" text-anchor="middle" font-family="{f}" font-size="15" font-weight="700" fill="#065F46">{e(s["pass_txt"])}</text>'
            f'<rect x="390" y="{y_out}" width="312" height="44" rx="10" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.6"/>'
            f'<text x="546" y="{y_out + 27}" text-anchor="middle" font-family="{f}" font-size="15" font-weight="700" fill="#991B1B">{e(s["fail_txt"])}</text>'
        )
    else:
        outcome_svg = (
            f'<rect x="58" y="{y_out}" width="644" height="44" rx="10" fill="#FFFFFF" stroke="{th["border"]}" stroke-width="1.6"/>'
            f'<text x="380" y="{y_out + 27}" text-anchor="middle" font-family="{f}" font-size="15.5" font-weight="700" fill="{th["title"]}">{e(s["pass_txt"])}</text>'
        )

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <defs>
    <filter id="card-shadow" x="-3%" y="-5%" width="106%" height="114%">
      <feDropShadow dx="0" dy="3" stdDeviation="4" flood-color="#0F172A" flood-opacity="0.07"/>
    </filter>
  </defs>

  <!-- Outer rounded card -->
  <rect x="6" y="6" width="{W - 12}" height="{H - 12}" rx="18" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>

  <!-- Header -->
  <text x="34" y="44" font-family="{f}" font-size="21" font-weight="700" fill="#0F172A">{e(d["header"])}</text>
  <rect x="652" y="21" width="74" height="28" rx="14" fill="#E2E8F0"/>
  <text x="689" y="40" text-anchor="middle" font-family="{m}" font-size="13.5" font-weight="700" fill="#334155">{step_idx + 1} / {total}</text>

  <!-- Stepper bar -->
  {"".join(stepper_svg)}

  <!-- Big Focus Card -->
  <g filter="url(#card-shadow)">
    <rect x="34" y="118" width="692" height="244" rx="16" fill="{th["bg"]}" stroke="{th["border"]}" stroke-width="2.4"/>
  </g>

  <!-- Badge pill -->
  <rect x="58" y="138" width="218" height="28" rx="14" fill="{th["pill_bg"]}"/>
  <text x="167" y="157" text-anchor="middle" font-family="{f}" font-size="12.5" font-weight="700" letter-spacing="0.5" fill="{th["pill_fg"]}">{e(s["badge"])}</text>

  <!-- Big Title & Description -->
  <text x="58" y="198" font-family="{f}" font-size="26" font-weight="700" fill="{th["title"]}">{e(s["title"])}</text>
  <text x="58" y="226" font-family="{f}" font-size="16" font-weight="500" fill="{th["body"]}">{e(s["desc"])}</text>

  {opt_svg}
  {outcome_svg}

  <!-- Bottom takeaway bar -->
  <rect x="34" y="380" width="692" height="38" rx="10" fill="#FFFFFF" stroke="#E2E8F0" stroke-width="1.2"/>
  <text x="380" y="404" text-anchor="middle" font-family="{f}" font-size="14.5" font-weight="600" fill="#334155">{e(s["footer"])}</text>
</svg>
'''


def generate_gif(lang: str, sample_dir: pathlib.Path | None = None) -> None:
    out_gif = OUT_DIR / f"pipeline.{lang}.gif"
    steps_count = len(DATA[lang]["steps"])
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = pathlib.Path(tmp)
        magick_args = ["magick", "-dispose", "background"]
        for i in range(steps_count):
            svg_path = tmp_dir / f"step_{i:02d}.svg"
            png_path = tmp_dir / f"step_{i:02d}.png"
            svg_path.write_text(build_frame_svg(lang, i), encoding="utf-8")
            subprocess.run(
                ["rsvg-convert", "-w", str(W), "-h", str(H), str(svg_path), "-o", str(png_path)],
                check=True,
            )
            if sample_dir is not None and i in (0, 1, 5, 7):
                sample_dir.mkdir(parents=True, exist_ok=True)
                (sample_dir / f"{lang}_step_{i}.png").write_bytes(png_path.read_bytes())
            # 240 cs = 2.4s per step (3.0s on final step)
            delay = 300 if i == steps_count - 1 else 240
            magick_args += ["-delay", str(delay), str(png_path)]
        magick_args += ["-loop", "0", "-layers", "Optimize", str(out_gif)]
        subprocess.run(magick_args, check=True)
    print(f"Generated {out_gif} ({steps_count} frames, {out_gif.stat().st_size / 1024:.1f} KB)")


def main() -> None:
    import os
    sample_env = os.environ.get("SAMPLE_DIR")
    sample_dir = pathlib.Path(sample_env) if sample_env else None
    for lang in ("en", "zh-TW"):
        generate_gif(lang, sample_dir=sample_dir)


if __name__ == "__main__":
    main()

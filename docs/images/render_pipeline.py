#!/usr/bin/env python3
"""Render docs/images/pipeline.en.png and pipeline.zh-TW.png from crisp SVG.

Usage:
    python3 docs/images/render_pipeline.py
Requires:
    rsvg-convert (librsvg)
"""

from __future__ import annotations

import pathlib
import subprocess
import tempfile
from xml.sax.saxutils import escape

OUT_DIR = pathlib.Path(__file__).resolve().parent

SPECS = {
    "en": {
        "title": "Zhiyi Pipeline",
        "subtitle": "You maintain the map · AI rebuilds the code · fail-closed gates",
        "legend_role": "Human / Role",
        "legend_gate": "Fail-closed Gate",
        "legend_opt": "Optional Gate",
        "legend_out": "Verified Output",
        "you_title": "You + Maintainer Agent",
        "you_sub": "structure_map.md · spec.md",
        "g1_tag": "OPTIONAL GATE",
        "g1_title": "zhiyi gate map",
        "g1_sub": "Overall Auditor · PASS / BLOCK",
        "block_lbl": "BLOCK",
        "pipe_title": "ZHIYI PIPELINE (PER UNIT · FAIL-CLOSED)",
        "kp1_title": "KP1 · Prep Check",
        "kp1_sub": "Spec & map lint",
        "arch_title": "Architect",
        "arch_sub": "Design + test cases",
        "kp2_title": "KP2 · Design + Cold Audit",
        "kp2_sub": "Stateless check & review",
        "build_title": "Builder",
        "build_sub": "1 fn at a time · never sees tests",
        "kp3_title": "KP3 · Sandbox Tests",
        "kp3_sub": "Isolated bwrap run",
        "kp4_title": "KP4 · Assemble",
        "kp4_sub": "Package + Git guard",
        "fail_lbl": "fail",
        "fail_up_lbl": "fail: fix upstream",
        "unit_title": "Verified Unit",
        "unit_sub": "Low-CC · replaceable",
        "g2_tag": "OPTIONAL GATE",
        "g2_title": "zhiyi gate diff",
        "g2_sub": "Before PR · PASS / FAIL / UNSURE",
        "fail_gate_lbl": "FAIL",
        "pr_title": "Pull Request",
        "pr_sub": "Ready for human review",
        "font": "'Liberation Sans', 'Noto Sans', sans-serif",
        "mono": "'Liberation Mono', 'Noto Sans Mono CJK TC', monospace",
    },
    "zh-TW": {
        "title": "Zhiyi 產線運作流程",
        "subtitle": "你維護結構圖 · AI 重建程式碼 · 失敗即停關卡",
        "legend_role": "人 / 角色",
        "legend_gate": "失敗即停關卡",
        "legend_opt": "選用總審查",
        "legend_out": "驗證產出",
        "you_title": "你 + Maintainer 代理",
        "you_sub": "structure_map.md · spec.md",
        "g1_tag": "選用關卡",
        "g1_title": "zhiyi gate map",
        "g1_sub": "Overall Auditor · PASS / BLOCK",
        "block_lbl": "BLOCK",
        "pipe_title": "ZHIYI 產線（逐單元建置 · 失敗即停）",
        "kp1_title": "KP1 · 準備檢查",
        "kp1_sub": "結構圖與規格檢查",
        "arch_title": "Architect",
        "arch_sub": "設計 + 測試案例",
        "kp2_title": "KP2 · 設計檢查 + 冷審核",
        "kp2_sub": "無對話紀錄獨立審查",
        "build_title": "Builder",
        "build_sub": "一次寫一函式 · 看不到測試",
        "kp3_title": "KP3 · 沙箱跑測試",
        "kp3_sub": "bwrap 隔離執行",
        "kp4_title": "KP4 · 組裝",
        "kp4_sub": "合併 + Git 防護",
        "fail_lbl": "失敗",
        "fail_up_lbl": "失敗：往上游修",
        "unit_title": "驗證完成的單元",
        "unit_sub": "低複雜度 · 可隨時重建",
        "g2_tag": "選用關卡",
        "g2_title": "zhiyi gate diff",
        "g2_sub": "開 PR 前 · PASS / FAIL / UNSURE",
        "fail_gate_lbl": "FAIL",
        "pr_title": "Pull Request",
        "pr_sub": "交付人類審查",
        "font": "'Noto Sans CJK TC', 'Liberation Sans', sans-serif",
        "mono": "'Noto Sans Mono CJK TC', 'Liberation Mono', monospace",
    },
}


def build_svg(t: dict[str, str]) -> str:
    f = t["font"]
    m = t["mono"]
    e = escape

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="940" height="630" viewBox="0 0 940 630">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#475569"/>
    </marker>
    <marker id="arr-red" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#DC2626"/>
    </marker>
    <marker id="arr-amber" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.5 L 9 5 L 0 8.5 z" fill="#D97706"/>
    </marker>
    <filter id="shadow" x="-4%" y="-6%" width="108%" height="118%">
      <feDropShadow dx="0" dy="2" stdDeviation="3" flood-color="#0F172A" flood-opacity="0.06"/>
    </filter>
  </defs>

  <!-- Canvas card (works cleanly on both GitHub light & dark backgrounds) -->
  <rect x="6" y="6" width="928" height="618" rx="18" fill="#F8FAFC" stroke="#CBD5E1" stroke-width="1.5"/>

  <!-- Header -->
  <text x="34" y="42" font-family="{f}" font-size="20" font-weight="700" fill="#0F172A">{e(t["title"])}</text>
  <text x="34" y="62" font-family="{f}" font-size="12.5" fill="#64748B">{e(t["subtitle"])}</text>

  <!-- Legend -->
  <g transform="translate(446, 28)" font-family="{f}" font-size="11.5" font-weight="600" fill="#334155">
    <rect x="0" y="0" width="12" height="12" rx="3" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.5"/>
    <text x="18" y="10">{e(t["legend_role"])}</text>

    <rect x="112" y="0" width="12" height="12" rx="3" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.5"/>
    <text x="130" y="10">{e(t["legend_gate"])}</text>

    <rect x="242" y="0" width="12" height="12" rx="3" fill="#FFFBEB" stroke="#D97706" stroke-width="1.5" stroke-dasharray="3 2"/>
    <text x="260" y="10">{e(t["legend_opt"])}</text>

    <rect x="358" y="0" width="12" height="12" rx="3" fill="#ECFDF5" stroke="#059669" stroke-width="1.5"/>
    <text x="376" y="10">{e(t["legend_out"])}</text>
  </g>

  <!-- ==================== ROW 1: UPSTREAM ==================== -->
  <!-- You + Maintainer -->
  <g filter="url(#shadow)">
    <rect x="36" y="92" width="404" height="72" rx="12" fill="#EEF2FF" stroke="#4F46E5" stroke-width="2"/>
    <text x="58" y="122" font-family="{f}" font-size="15.5" font-weight="700" fill="#1E1B4B">{e(t["you_title"])}</text>
    <text x="58" y="146" font-family="{m}" font-size="12.5" fill="#4338CA">{e(t["you_sub"])}</text>
  </g>

  <!-- Optional Gate 1: zhiyi gate map -->
  <g filter="url(#shadow)">
    <rect x="526" y="92" width="324" height="72" rx="12" fill="#FFFBEB" stroke="#D97706" stroke-width="1.8" stroke-dasharray="6 4"/>
    <rect x="752" y="101" width="86" height="19" rx="9" fill="#FEF3C7" stroke="#F59E0B" stroke-width="1"/>
    <text x="795" y="114" text-anchor="middle" font-family="{f}" font-size="9.5" font-weight="700" fill="#B45309">{e(t["g1_tag"])}</text>
    <text x="546" y="122" font-family="{m}" font-size="14.5" font-weight="700" fill="#92400E">{e(t["g1_title"])}</text>
    <text x="546" y="146" font-family="{f}" font-size="12" fill="#B45309">{e(t["g1_sub"])}</text>
  </g>

  <!-- You -> Gate 1 (forward) -->
  <path d="M 440 120 L 522 120" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>
  <!-- Gate 1 -> You (BLOCK return) -->
  <path d="M 526 142 L 444 142" fill="none" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arr-red)"/>
  <rect x="459" y="147" width="48" height="16" rx="4" fill="#FEF2F2"/>
  <text x="483" y="159" text-anchor="middle" font-family="{m}" font-size="10.5" font-weight="700" fill="#DC2626">{e(t["block_lbl"])}</text>

  <!-- ==================== PIPELINE CONTAINER ==================== -->
  <rect x="36" y="206" width="814" height="278" rx="14" fill="#FFFFFF" stroke="#CBD5E1" stroke-width="1.5"/>
  <text x="176" y="229" font-family="{f}" font-size="11.5" font-weight="700" letter-spacing="0.6" fill="#64748B">{e(t["pipe_title"])}</text>

  <!-- Entry arrow from You/Gate1 down into KP1 -->
  <path d="M 688 164 L 688 182 L 138 182 L 138 244" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>

  <!-- ==================== ROW 2 (LEFT -> RIGHT) ==================== -->
  <!-- KP1 -->
  <g filter="url(#shadow)">
    <rect x="56" y="248" width="186" height="76" rx="11" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="149" y="280" text-anchor="middle" font-family="{f}" font-size="14" font-weight="700" fill="#991B1B">{e(t["kp1_title"])}</text>
    <text x="149" y="303" text-anchor="middle" font-family="{f}" font-size="12" fill="#B91C1C">{e(t["kp1_sub"])}</text>
  </g>

  <!-- Architect -->
  <g filter="url(#shadow)">
    <rect x="292" y="248" width="236" height="76" rx="11" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.8"/>
    <text x="410" y="280" text-anchor="middle" font-family="{f}" font-size="15" font-weight="700" fill="#1E1B4B">{e(t["arch_title"])}</text>
    <text x="410" y="303" text-anchor="middle" font-family="{f}" font-size="12.5" fill="#4338CA">{e(t["arch_sub"])}</text>
  </g>

  <!-- KP2 -->
  <g filter="url(#shadow)">
    <rect x="578" y="248" width="252" height="76" rx="11" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="704" y="280" text-anchor="middle" font-family="{f}" font-size="14" font-weight="700" fill="#991B1B">{e(t["kp2_title"])}</text>
    <text x="704" y="303" text-anchor="middle" font-family="{f}" font-size="12" fill="#B91C1C">{e(t["kp2_sub"])}</text>
  </g>

  <!-- Row 2 forward arrows -->
  <path d="M 242 286 L 288 286" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>
  <path d="M 528 286 L 574 286" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>

  <!-- KP1 fail -> You -->
  <path d="M 102 248 L 102 168" fill="none" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arr-red)"/>
  <rect x="64" y="186" width="32" height="16" rx="4" fill="#FEF2F2"/>
  <text x="80" y="198" text-anchor="middle" font-family="{f}" font-size="10.5" font-weight="700" fill="#DC2626">{e(t["fail_lbl"])}</text>

  <!-- KP2 fail -> You (clean top channel at y=194) -->
  <path d="M 730 248 L 730 194 L 366 194 L 366 168" fill="none" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arr-red)"/>
  <rect x="530" y="186" width="38" height="16" rx="4" fill="#FEF2F2"/>
  <text x="549" y="198" text-anchor="middle" font-family="{f}" font-size="10.5" font-weight="700" fill="#DC2626">{e(t["fail_lbl"])}</text>

  <!-- ==================== ROW 3 (RIGHT -> LEFT) ==================== -->
  <!-- Builder -->
  <g filter="url(#shadow)">
    <rect x="578" y="388" width="252" height="76" rx="11" fill="#EEF2FF" stroke="#4F46E5" stroke-width="1.8"/>
    <text x="704" y="420" text-anchor="middle" font-family="{f}" font-size="15" font-weight="700" fill="#1E1B4B">{e(t["build_title"])}</text>
    <text x="704" y="443" text-anchor="middle" font-family="{f}" font-size="12" fill="#4338CA">{e(t["build_sub"])}</text>
  </g>

  <!-- KP3 -->
  <g filter="url(#shadow)">
    <rect x="292" y="388" width="236" height="76" rx="11" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="410" y="420" text-anchor="middle" font-family="{f}" font-size="14" font-weight="700" fill="#991B1B">{e(t["kp3_title"])}</text>
    <text x="410" y="443" text-anchor="middle" font-family="{f}" font-size="12" fill="#B91C1C">{e(t["kp3_sub"])}</text>
  </g>

  <!-- KP4 -->
  <g filter="url(#shadow)">
    <rect x="56" y="388" width="186" height="76" rx="11" fill="#FEF2F2" stroke="#DC2626" stroke-width="1.8"/>
    <text x="149" y="420" text-anchor="middle" font-family="{f}" font-size="14" font-weight="700" fill="#991B1B">{e(t["kp4_title"])}</text>
    <text x="149" y="443" text-anchor="middle" font-family="{f}" font-size="12" fill="#B91C1C">{e(t["kp4_sub"])}</text>
  </g>

  <!-- KP2 -> Builder (down) -->
  <path d="M 704 324 L 704 384" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>
  <!-- Builder -> KP3 (left) -->
  <path d="M 578 426 L 532 426" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>
  <!-- KP3 -> KP4 (left) -->
  <path d="M 292 426 L 246 426" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>

  <!-- KP3 fail -> Architect (straight up!) -->
  <path d="M 410 388 L 410 328" fill="none" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arr-red)"/>
  <rect x="348" y="348" width="124" height="18" rx="4" fill="#FEF2F2"/>
  <text x="410" y="361" text-anchor="middle" font-family="{f}" font-size="10.5" font-weight="700" fill="#DC2626">{e(t["fail_up_lbl"])}</text>

  <!-- ==================== ROW 4: OUTPUT & PRE-PR GATE ==================== -->
  <!-- KP4 -> Verified Unit -->
  <path d="M 149 464 L 149 518" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>

  <!-- Verified Unit -->
  <g filter="url(#shadow)">
    <rect x="36" y="522" width="226" height="72" rx="12" fill="#ECFDF5" stroke="#059669" stroke-width="2"/>
    <circle cx="62" cy="552" r="10" fill="#059669"/>
    <path d="M 57.5 552 L 60.5 555 L 66.5 548.5" fill="none" stroke="#FFFFFF" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
    <text x="80" y="557" font-family="{f}" font-size="15" font-weight="700" fill="#065F46">{e(t["unit_title"])}</text>
    <text x="80" y="578" font-family="{f}" font-size="12" fill="#047857">{e(t["unit_sub"])}</text>
  </g>

  <!-- Verified Unit -> Gate 2 -->
  <path d="M 262 558 L 310 558" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>

  <!-- Optional Gate 2: zhiyi gate diff -->
  <g filter="url(#shadow)">
    <rect x="314" y="522" width="296" height="72" rx="12" fill="#FFFBEB" stroke="#D97706" stroke-width="1.8" stroke-dasharray="6 4"/>
    <rect x="514" y="531" width="86" height="19" rx="9" fill="#FEF3C7" stroke="#F59E0B" stroke-width="1"/>
    <text x="557" y="544" text-anchor="middle" font-family="{f}" font-size="9.5" font-weight="700" fill="#B45309">{e(t["g2_tag"])}</text>
    <text x="334" y="552" font-family="{m}" font-size="14.5" font-weight="700" fill="#92400E">{e(t["g2_title"])}</text>
    <text x="334" y="576" font-family="{f}" font-size="12" fill="#B45309">{e(t["g2_sub"])}</text>
  </g>

  <!-- Gate 2 -> PR -->
  <path d="M 610 558 L 658 558" fill="none" stroke="#475569" stroke-width="2" marker-end="url(#arr)"/>

  <!-- Pull Request -->
  <g filter="url(#shadow)">
    <rect x="662" y="522" width="188" height="72" rx="12" fill="#ECFDF5" stroke="#059669" stroke-width="2"/>
    <text x="756" y="554" text-anchor="middle" font-family="{f}" font-size="15.5" font-weight="700" fill="#065F46">{e(t["pr_title"])}</text>
    <text x="756" y="577" text-anchor="middle" font-family="{f}" font-size="12" fill="#047857">{e(t["pr_sub"])}</text>
  </g>

  <!-- Gate 2 FAIL -> You (clean right rail at x=892, up to top row) -->
  <path d="M 462 594 L 462 610 L 894 610 L 894 76 L 238 76 L 238 88" fill="none" stroke="#DC2626" stroke-width="1.8" stroke-dasharray="4 3" marker-end="url(#arr-red)"/>
  <rect x="872" y="340" width="44" height="18" rx="4" fill="#FEF2F2"/>
  <text x="894" y="353" text-anchor="middle" font-family="{m}" font-size="10.5" font-weight="700" fill="#DC2626">{e(t["fail_gate_lbl"])}</text>
</svg>
'''


def main() -> None:
    for lang, spec in SPECS.items():
        svg_text = build_svg(spec)
        out_png = OUT_DIR / f"pipeline.{lang}.png"
        with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False, encoding="utf-8") as tmp:
            tmp.write(svg_text)
            tmp_path = pathlib.Path(tmp.name)
        try:
            subprocess.run(
                ["rsvg-convert", "-z", "2", "-o", str(out_png), str(tmp_path)],
                check=True,
            )
            print(f"Wrote {out_png}")
        finally:
            tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()

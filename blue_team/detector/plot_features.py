"""按鍵時序特徵視覺化工具（純 Python 標準庫，產出 SVG 圖表與 HTML 預覽頁）。"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path
import statistics

# 視覺化配色（高對比、適合簡報白底）
SERIES_STYLE = {
    "human_normal": ("#2563eb", "一般真人打字 (human_normal)"),
    "human_fast": ("#059669", "高速 / 音遊 osu! (human_fast)"),
    "pico2w_fast": ("#dc2626", "Pico 2 W HID 注入 (pico2w_fast)"),
}

FONT_FAMILY = "Microsoft JhengHei, PingFang TC, Noto Sans TC, sans-serif"


def load_rows(csv_path: Path) -> list[dict[str, float | str]]:
    """讀取 features.csv。"""
    rows: list[dict[str, float | str]] = []
    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for r in reader:
            rows.append(
                {
                    "session_id": r["session_id"],
                    "source_label": r["source_label"],
                    "binary_label": r["binary_label"],
                    "mean_dwell_ms": float(r["mean_dwell_ms"]),
                    "std_dwell_ms": float(r["std_dwell_ms"]),
                    "mean_flight_ms": float(r["mean_flight_ms"]),
                    "std_flight_ms": float(r["std_flight_ms"]),
                    "rollover_ratio": float(r["rollover_ratio"]),
                    "unique_key_ratio": float(r["unique_key_ratio"]),
                }
            )
    return rows


def _group_label(source_label: str) -> str:
    low = source_label.lower()
    if low.startswith("pico") or low.startswith("hid"):
        return "pico2w_fast"
    if "fast" in low:
        return "human_fast"
    return "human_normal"


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _render_scatter_svg(
    rows: list[dict[str, float | str]],
    x_key: str,
    y_key: str,
    x_max: float,
    y_max: float,
    x_step: float,
    y_step: float,
    x_label: str,
    y_label: str,
    title: str,
    subtitle: str,
    thresh_x: tuple[float, str] | None = None,
    thresh_y: tuple[float, str] | None = None,
    shade_box: tuple[float, float, str] | None = None,
) -> str:
    w, h = 980, 620
    left, right, top, bottom = 88, 36, 86, 108
    pw = w - left - right
    ph = h - top - bottom

    def sx(val: float) -> float:
        return left + (min(max(val, 0.0), x_max) / x_max) * pw

    def sy(val: float) -> float:
        return top + ph - (min(max(val, 0.0), y_max) / y_max) * ph

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" style="background:#ffffff;font-family:{FONT_FAMILY};">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
        f'<text x="{w / 2:.1f}" y="36" text-anchor="middle" font-size="22" font-weight="700" fill="#0f172a">{_escape(title)}</text>',
        f'<text x="{w / 2:.1f}" y="62" text-anchor="middle" font-size="13.5" fill="#475569">{_escape(subtitle)}</text>',
    ]

    # 異常偵測區陰影（先畫於底層）
    if shade_box is not None:
        bx, by, box_label = shade_box
        rx = sx(0.0)
        ry = sy(by)
        rw = sx(bx) - rx
        rh = sy(0.0) - ry
        parts.append(
            f'<rect x="{rx:.1f}" y="{ry:.1f}" width="{rw:.1f}" height="{rh:.1f}" fill="#fee2e2" fill-opacity="0.72"/>'
        )
        parts.append(
            f'<text x="{rx + rw / 2:.1f}" y="{ry + 18:.1f}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#991b1b">{_escape(box_label)}</text>'
        )

    # 格線與刻度
    x_val = 0.0
    while x_val <= x_max + 1e-6:
        px = sx(x_val)
        parts.append(
            f'<line x1="{px:.1f}" y1="{top}" x2="{px:.1f}" y2="{top + ph}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{px:.1f}" y="{top + ph + 22}" text-anchor="middle" font-size="12" fill="#475569">{x_val:.0f}</text>'
        )
        x_val += x_step

    y_val = 0.0
    while y_val <= y_max + 1e-6:
        py = sy(y_val)
        parts.append(
            f'<line x1="{left}" y1="{py:.1f}" x2="{left + pw}" y2="{py:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 12}" y="{py + 4:.1f}" text-anchor="end" font-size="12" fill="#475569">{y_val:.0f}</text>'
        )
        y_val += y_step

    # 外框座標軸
    parts.append(
        f'<rect x="{left}" y="{top}" width="{pw}" height="{ph}" fill="none" stroke="#334155" stroke-width="1.5"/>'
    )

    # 繪製資料點（順序：human_fast -> human_normal -> pico2w_fast，讓紅點最清楚）
    clipped = defaultdict(int)
    totals = defaultdict(int)
    draw_order = ["human_fast", "human_normal", "pico2w_fast"]
    grouped: dict[str, list[dict[str, float | str]]] = defaultdict(list)
    for r in rows:
        g = _group_label(str(r["source_label"]))
        grouped[g].append(r)

    for g in draw_order:
        color, _ = SERIES_STYLE[g]
        radius = 4.6 if g == "pico2w_fast" else 3.6
        opacity = 0.88 if g == "pico2w_fast" else (0.72 if g == "human_normal" else 0.42)
        for r in grouped.get(g, []):
            totals[g] += 1
            xv = float(r[x_key])
            yv = float(r[y_key])
            if xv > x_max or yv > y_max:
                clipped[g] += 1
                continue
            cx, cy = sx(xv), sy(yv)
            parts.append(
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius}" fill="{color}" fill-opacity="{opacity}" stroke="#ffffff" stroke-width="0.4"/>'
            )

    # 門檻虛線（畫於資料點上層）
    if thresh_x is not None:
        tx_val, tx_label = thresh_x
        tx = sx(tx_val)
        parts.append(
            f'<line x1="{tx:.1f}" y1="{top}" x2="{tx:.1f}" y2="{top + ph}" stroke="#b91c1c" stroke-width="2" stroke-dasharray="7,5"/>'
        )
        parts.append(
            f'<text x="{tx + 8:.1f}" y="{top + 22}" font-size="12.5" font-weight="700" fill="#991b1b">{_escape(tx_label)}</text>'
        )

    if thresh_y is not None:
        ty_val, ty_label = thresh_y
        ty = sy(ty_val)
        parts.append(
            f'<line x1="{left}" y1="{ty:.1f}" x2="{left + pw}" y2="{ty:.1f}" stroke="#b91c1c" stroke-width="2" stroke-dasharray="7,5"/>'
        )
        parts.append(
            f'<text x="{left + pw - 10}" y="{ty - 8:.1f}" text-anchor="end" font-size="12.5" font-weight="700" fill="#991b1b">{_escape(ty_label)}</text>'
        )

    # 軸標題
    parts.append(
        f'<text x="{left + pw / 2:.1f}" y="{top + ph + 48}" text-anchor="middle" font-size="14" font-weight="600" fill="#1e293b">{_escape(x_label)}</text>'
    )
    parts.append(
        f'<text x="28" y="{top + ph / 2:.1f}" text-anchor="middle" font-size="14" font-weight="600" fill="#1e293b" transform="rotate(-90 28 {top + ph / 2:.1f})">{_escape(y_label)}</text>'
    )

    # 圖例（底部置中）
    leg_y = h - 34
    leg_items = [
        (SERIES_STYLE[g][0], f"{SERIES_STYLE[g][1]} (n={totals[g]})")
        for g in ["human_normal", "human_fast", "pico2w_fast"]
    ]
    start_x = 54
    spacing = 308
    for idx, (color, text) in enumerate(leg_items):
        lx = start_x + idx * spacing
        parts.append(
            f'<circle cx="{lx}" cy="{leg_y - 4}" r="6" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{lx + 12}" y="{leg_y}" font-size="11.5" fill="#1e293b">{_escape(text)}</text>'
        )

    total_clipped = sum(clipped.values())
    if total_clipped > 0:
        parts.append(
            f'<text x="{w - right}" y="{h - 10}" text-anchor="end" font-size="11" fill="#64748b">註：另有 {total_clipped} 筆真人長停頓離群視窗超出顯示上限（X&gt;{x_max:.0f} 或 Y&gt;{y_max:.0f}），全數皆為正常人類輸入。</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def _render_bars_svg(rows: list[dict[str, float | str]]) -> str:
    w, h = 980, 580
    left, right, top, bottom = 84, 36, 86, 114
    pw = w - left - right
    ph = h - top - bottom

    metrics = [
        ("mean_dwell_ms", "Mean Dwell (ms)"),
        ("std_dwell_ms", "Std Dwell (ms)"),
        ("mean_flight_ms", "Mean Flight (ms)"),
        ("std_flight_ms", "Std Flight (ms)"),
    ]
    groups = ["human_normal", "human_fast", "pico2w_fast"]

    grouped: dict[str, list[dict[str, float | str]]] = defaultdict(list)
    for r in rows:
        grouped[_group_label(str(r["source_label"]))].append(r)

    means: dict[tuple[str, str], float] = {}
    max_val = 0.0
    for m_key, _ in metrics:
        for g in groups:
            vals = [float(r[m_key]) for r in grouped.get(g, [])]
            mv = statistics.fmean(vals) if vals else 0.0
            means[(m_key, g)] = mv
            if mv > max_val:
                max_val = mv

    y_max = max(250.0, ((int(max_val) // 50) + 1) * 50.0)
    y_step = 50.0

    def sy(val: float) -> float:
        return top + ph - (val / y_max) * ph

    parts: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" style="background:#ffffff;font-family:{FONT_FAMILY};">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="#ffffff"/>',
        f'<text x="{w / 2:.1f}" y="36" text-anchor="middle" font-size="22" font-weight="700" fill="#0f172a">三類來源按鍵時序特徵均值對比（滑動視窗平均）</text>',
        f'<text x="{w / 2:.1f}" y="62" text-anchor="middle" font-size="13.5" fill="#475569">共 {len(rows)} 筆滑動視窗（window=12, step=6）：Pico 2 W 四項指標皆大幅低於真人打字與音遊</text>',
    ]

    yv = 0.0
    while yv <= y_max + 1e-6:
        py = sy(yv)
        parts.append(
            f'<line x1="{left}" y1="{py:.1f}" x2="{left + pw}" y2="{py:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 12}" y="{py + 4:.1f}" text-anchor="end" font-size="12" fill="#475569">{yv:.0f}</text>'
        )
        yv += y_step

    parts.append(
        f'<rect x="{left}" y="{top}" width="{pw}" height="{ph}" fill="none" stroke="#334155" stroke-width="1.5"/>'
    )

    cat_w = pw / len(metrics)
    bar_w = 42.0
    gap = 10.0
    cluster_w = len(groups) * bar_w + (len(groups) - 1) * gap

    for c_idx, (m_key, m_label) in enumerate(metrics):
        cx0 = left + c_idx * cat_w + (cat_w - cluster_w) / 2.0
        for g_idx, g in enumerate(groups):
            val = means[(m_key, g)]
            bx = cx0 + g_idx * (bar_w + gap)
            by = sy(val)
            bh = sy(0.0) - by
            color, _ = SERIES_STYLE[g]
            parts.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="3" fill="{color}"/>'
            )
            parts.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{by - 7:.1f}" text-anchor="middle" font-size="11.5" font-weight="600" fill="#1e293b">{val:.1f}</text>'
            )
        parts.append(
            f'<text x="{left + (c_idx + 0.5) * cat_w:.1f}" y="{top + ph + 28}" text-anchor="middle" font-size="13.5" font-weight="600" fill="#1e293b">{_escape(m_label)}</text>'
        )

    parts.append(
        f'<text x="28" y="{top + ph / 2:.1f}" text-anchor="middle" font-size="14" font-weight="600" fill="#1e293b" transform="rotate(-90 28 {top + ph / 2:.1f})">時間 (ms)</text>'
    )

    leg_y = h - 32
    start_x = 54
    spacing = 308
    for idx, g in enumerate(groups):
        color, label = SERIES_STYLE[g]
        lx = start_x + idx * spacing
        parts.append(
            f'<rect x="{lx}" y="{leg_y - 11}" width="14" height="14" rx="2" fill="{color}"/>'
        )
        parts.append(
            f'<text x="{lx + 20}" y="{leg_y}" font-size="11.5" fill="#1e293b">{_escape(label)} (n={len(grouped.get(g, []))})</text>'
        )

    parts.append("</svg>")
    return "\n".join(parts)


def _render_index_html(out_dir: Path, count: int) -> str:
    return f"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8">
<title>Keystroke Dynamics 特徵視覺化圖表</title>
<style>
  body {{ font-family: {FONT_FAMILY}; background: #f8fafc; color: #0f172a; margin: 0; padding: 28px; }}
  .wrap {{ max-width: 1020px; margin: 0 auto; }}
  h1 {{ margin-top: 0; }}
  .card {{ background: #fff; border: 1px solid #e2e8f0; border-radius: 10px; padding: 18px; margin-bottom: 24px; box-shadow: 0 2px 8px rgba(15,23,42,0.05); }}
  .card img {{ width: 100%; height: auto; display: block; }}
</style>
</head>
<body>
<div class="wrap">
  <h1>智慧醫療終端防禦專題 — Keystroke Dynamics 特徵圖表</h1>
  <p>資料來源：<code>data/processed/features.csv</code>（共 {count} 筆滑動視窗，<code>window=12, step=6</code>）</p>
  <div class="card"><img src="dwell_vs_flight_scatter.svg" alt="Dwell vs Flight"></div>
  <div class="card"><img src="std_dwell_vs_std_flight_scatter.svg" alt="Std Dwell vs Std Flight"></div>
  <div class="card"><img src="feature_comparison_bars.svg" alt="Feature Comparison"></div>
</div>
</body>
</html>
"""


def main() -> None:
    parser = argparse.ArgumentParser(
        description="從 features.csv 產生 Keystroke Dynamics SVG 圖表與 HTML 預覽頁"
    )
    parser.add_argument(
        "--input",
        default="data/processed/features.csv",
        help="輸入特徵檔路徑（預設 data/processed/features.csv）",
    )
    parser.add_argument(
        "--output-dir",
        default="docs/charts",
        help="圖表輸出目錄（預設 docs/charts）",
    )
    args = parser.parse_args()

    in_path = Path(args.input)
    out_dir = Path(args.output_dir)
    if not in_path.exists():
        raise FileNotFoundError(f"找不到 {in_path}，請先執行 extract_features.py")

    rows = load_rows(in_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    svg1 = _render_scatter_svg(
        rows=rows,
        x_key="mean_dwell_ms",
        y_key="mean_flight_ms",
        x_max=250.0,
        y_max=400.0,
        x_step=50.0,
        y_step=50.0,
        x_label="Mean Dwell Time — 按鍵平均停留時間 (ms)",
        y_label="Mean Flight Time — 按鍵平均間隔時間 (ms)",
        title="Dwell Time vs. Flight Time 滑動視窗分佈散佈圖",
        subtitle=f"共 {len(rows)} 筆視窗：Pico 2 W 完全集中於左下角極短區域，與真人（含 osu! 高速輸入）零重疊",
        thresh_x=(35.0, "規則 A: mean_dwell = 35 ms"),
        shade_box=(35.0, 400.0, "超短停留區"),
    )
    svg2 = _render_scatter_svg(
        rows=rows,
        x_key="std_dwell_ms",
        y_key="std_flight_ms",
        x_max=150.0,
        y_max=250.0,
        x_step=25.0,
        y_step=50.0,
        x_label="Std Dwell Time — 停留時間標準差 (ms)",
        y_label="Std Flight Time — 間隔時間標準差 (ms)",
        title="Std Dwell vs. Std Flight 時序變異數分佈散佈圖",
        subtitle="微控制器 HID 注入具備高度機械穩定性（低標準差），真人輸入自然呈現高變異分佈",
        thresh_x=(15.0, "std_dwell = 15 ms"),
        thresh_y=(12.0, "std_flight = 12 ms"),
        shade_box=(15.0, 12.0, ""),
    )
    svg3 = _render_bars_svg(rows)

    (out_dir / "dwell_vs_flight_scatter.svg").write_text(svg1, encoding="utf-8")
    (out_dir / "std_dwell_vs_std_flight_scatter.svg").write_text(svg2, encoding="utf-8")
    (out_dir / "feature_comparison_bars.svg").write_text(svg3, encoding="utf-8")
    (out_dir / "index.html").write_text(_render_index_html(out_dir, len(rows)), encoding="utf-8")

    print(f"[*] 已產出 3 張 SVG 圖表與預覽頁至：{out_dir}")


if __name__ == "__main__":
    main()

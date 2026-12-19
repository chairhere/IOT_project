"""按鍵時序資料彙整與滑動視窗特徵提取工具（僅使用 Python 標準庫）。"""

from __future__ import annotations

import argparse
from collections import defaultdict, deque
import csv
from pathlib import Path
import statistics

OUTPUT_FIELDNAMES = [
    "session_id",
    "source_label",
    "binary_label",
    "window_index",
    "mean_dwell_ms",
    "std_dwell_ms",
    "mean_flight_ms",
    "std_flight_ms",
    "rollover_ratio",
    "unique_key_ratio",
]


def classify_binary_label(source_label: str) -> str:
    """依 source_label 前綴對應為 pico2w 或 human 二元標籤。"""
    lower = source_label.strip().lower()
    if lower.startswith("pico") or lower.startswith("hid"):
        return "pico2w"
    return "human"


def _safe_mean(values: list[float]) -> float:
    return statistics.fmean(values) if values else 0.0


def _safe_stdev(values: list[float]) -> float:
    return statistics.stdev(values) if len(values) >= 2 else 0.0


def parse_session_csv(
    csv_path: Path,
) -> tuple[
    str,
    str,
    int,
    list[tuple[float, int]],
    list[tuple[float, int]],
    list[int],
]:
    """
    讀取單一 raw CSV，計算配對後的 (dwell_ms, vk_code)、(flight_ms, vk_code)
    與真實重疊按鍵旗標 rollover_flags（按下新鍵時是否仍有其他鍵未放開）。
    """
    session_id = csv_path.stem
    source_label = ""
    event_count = 0

    active_downs: dict[int, deque[float]] = defaultdict(deque)
    last_up_ts: float | None = None
    dwell_records: list[tuple[float, int]] = []
    flight_records: list[tuple[float, int]] = []
    rollover_flags: list[int] = []

    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            event_count += 1
            if not source_label:
                session_id = row.get("session_id") or csv_path.stem
                source_label = row.get("source_label") or csv_path.stem

            vk_code = int(row["vk_code"])
            event_type = row["event_type"].strip().lower()
            ts = float(row["timestamp_ms"])

            if event_type == "down":
                # 若非去識別化資料且同鍵已按下未放開，忽略 Windows 自動連發的重複 down
                if vk_code != 0 and active_downs[vk_code]:
                    continue
                is_rollover = 1 if any(bool(q) for q in active_downs.values()) else 0
                active_downs[vk_code].append(ts)
                if last_up_ts is not None:
                    flight_ms = ts - last_up_ts
                    # 排除超過 2000ms 的長停頓，並與真實重疊旗標對齊
                    if -1000.0 <= flight_ms <= 2000.0:
                        flight_records.append((flight_ms, vk_code))
                        rollover_flags.append(is_rollover)
            elif event_type == "up":
                if active_downs[vk_code]:
                    down_ts = active_downs[vk_code].popleft()
                    dwell_ms = ts - down_ts
                    if 0.0 <= dwell_ms <= 2000.0:
                        dwell_records.append((dwell_ms, vk_code))
                last_up_ts = ts

    return (
        session_id,
        source_label,
        event_count,
        dwell_records,
        flight_records,
        rollover_flags,
    )


def extract_windows(
    session_id: str,
    source_label: str,
    dwell_records: list[tuple[float, int]],
    flight_records: list[tuple[float, int]],
    rollover_flags: list[int],
    window_size: int,
    step: int,
) -> list[dict[str, str | int | float]]:
    """將單一錄製檔的 dwell / flight 序列切為滑動視窗特徵列。"""
    binary_label = classify_binary_label(source_label)
    usable_len = min(len(dwell_records), len(flight_records), len(rollover_flags))
    if usable_len < window_size:
        return []

    rows: list[dict[str, str | int | float]] = []
    window_idx = 0
    for start in range(0, usable_len - window_size + 1, step):
        end = start + window_size
        dwell_slice = dwell_records[start:end]
        flight_slice = flight_records[start:end]
        roll_slice = rollover_flags[start:end]

        dwell_vals = [d for d, _ in dwell_slice]
        flight_vals = [f for f, _ in flight_slice]
        vk_vals = [vk for _, vk in dwell_slice]

        rollover_ratio = (
            sum(roll_slice) / len(roll_slice) if roll_slice else 0.0
        )
        if all(vk == 0 for vk in vk_vals):
            unique_key_ratio = -1.0
        else:
            unique_key_ratio = len(set(vk_vals)) / len(vk_vals)

        rows.append(
            {
                "session_id": session_id,
                "source_label": source_label,
                "binary_label": binary_label,
                "window_index": window_idx,
                "mean_dwell_ms": round(_safe_mean(dwell_vals), 4),
                "std_dwell_ms": round(_safe_stdev(dwell_vals), 4),
                "mean_flight_ms": round(_safe_mean(flight_vals), 4),
                "std_flight_ms": round(_safe_stdev(flight_vals), 4),
                "rollover_ratio": round(rollover_ratio, 4),
                "unique_key_ratio": round(unique_key_ratio, 4),
            }
        )
        window_idx += 1

    return rows


def main() -> None:
    parser = argparse.ArgumentParser(
        description="彙整 data/raw/*.csv 並提取滑動視窗按鍵時序特徵"
    )
    parser.add_argument(
        "--input-dir",
        default="data/raw",
        help="原始按鍵事件 CSV 目錄（預設 data/raw）",
    )
    parser.add_argument(
        "--output",
        default="data/processed/features.csv",
        help="輸出特徵 CSV 路徑（預設 data/processed/features.csv）",
    )
    parser.add_argument(
        "--window-size",
        type=int,
        default=12,
        help="滑動視窗大小（預設 12）",
    )
    parser.add_argument(
        "--step",
        type=int,
        default=6,
        help="滑動視窗步長（預設 6）",
    )
    args = parser.parse_args()

    input_dir = Path(args.input_dir)
    output_path = Path(args.output)
    csv_files = sorted(input_dir.glob("*.csv"))

    if not csv_files:
        print(f"[!] 在 {input_dir} 找不到任何 *.csv 檔案。")
        return

    all_feature_rows: list[dict[str, str | int | float]] = []
    file_summaries: list[dict[str, str | int | float]] = []
    grouped_dwell: dict[tuple[str, str], list[float]] = defaultdict(list)
    grouped_flight: dict[tuple[str, str], list[float]] = defaultdict(list)
    grouped_windows: dict[tuple[str, str], int] = defaultdict(int)
    grouped_rollover: dict[tuple[str, str], list[int]] = defaultdict(list)

    for csv_path in csv_files:
        (
            session_id,
            source_label,
            event_count,
            dwell_records,
            flight_records,
            rollover_flags,
        ) = parse_session_csv(csv_path)
        binary_label = classify_binary_label(source_label)
        window_rows = extract_windows(
            session_id=session_id,
            source_label=source_label,
            dwell_records=dwell_records,
            flight_records=flight_records,
            rollover_flags=rollover_flags,
            window_size=args.window_size,
            step=args.step,
        )
        all_feature_rows.extend(window_rows)

        dwell_vals = [d for d, _ in dwell_records]
        flight_vals = [f for f, _ in flight_records]
        rollover_pct = (
            100.0 * sum(rollover_flags) / len(rollover_flags)
            if rollover_flags
            else 0.0
        )

        file_summaries.append(
            {
                "file": csv_path.name,
                "label": source_label,
                "binary": binary_label,
                "events": event_count,
                "mean_dwell": _safe_mean(dwell_vals),
                "std_dwell": _safe_stdev(dwell_vals),
                "mean_flight": _safe_mean(flight_vals),
                "std_flight": _safe_stdev(flight_vals),
                "rollover_pct": rollover_pct,
                "windows": len(window_rows),
            }
        )

        key = (source_label, binary_label)
        grouped_dwell[key].extend(dwell_vals)
        grouped_flight[key].extend(flight_vals)
        grouped_windows[key] += len(window_rows)
        grouped_rollover[key].extend(rollover_flags)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=OUTPUT_FIELDNAMES)
        writer.writeheader()
        writer.writerows(all_feature_rows)

    print("=== [1/2] 單檔統計摘要表 ===")
    print(
        f"{'檔案名稱':<34} {'label':<14} {'events':>6} "
        f"{'dwell_m':>8} {'dwell_sd':>8} {'flight_m':>9} {'flight_sd':>9} "
        f"{'roll%':>7} {'win':>5}"
    )
    print("-" * 108)
    for s in file_summaries:
        print(
            f"{str(s['file']):<34} {str(s['label']):<14} {int(s['events']):>6} "
            f"{float(s['mean_dwell']):>8.2f} {float(s['std_dwell']):>8.2f} "
            f"{float(s['mean_flight']):>9.2f} {float(s['std_flight']):>9.2f} "
            f"{float(s['rollover_pct']):>6.1f}% {int(s['windows']):>5}"
        )

    print("\n=== [2/2] 類別彙總對照表 ===")
    print(
        f"{'source_label':<14} {'binary':<8} {'win':>5} "
        f"{'dwell_mean (min~max)':>24} {'flight_mean (min~max)':>26} {'roll%':>7}"
    )
    print("-" * 92)
    for key in sorted(grouped_dwell.keys()):
        source_label, binary_label = key
        dvals = grouped_dwell[key]
        fvals = grouped_flight[key]
        rvals = grouped_rollover[key]
        rpct = (100.0 * sum(rvals) / len(rvals)) if rvals else 0.0
        d_str = (
            f"{_safe_mean(dvals):.2f} ({min(dvals):.1f}~{max(dvals):.1f})"
            if dvals
            else "N/A"
        )
        f_str = (
            f"{_safe_mean(fvals):.2f} ({min(fvals):.1f}~{max(fvals):.1f})"
            if fvals
            else "N/A"
        )
        print(
            f"{source_label:<14} {binary_label:<8} {grouped_windows[key]:>5} "
            f"{d_str:>24} {f_str:>26} {rpct:>6.1f}%"
        )

    print(
        f"\n[*] 已產出滑動視窗特徵檔：{output_path} "
        f"(共 {len(all_feature_rows)} 筆視窗, window={args.window_size}, step={args.step})"
    )


if __name__ == "__main__":
    main()

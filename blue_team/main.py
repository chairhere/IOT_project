"""智慧醫療終端防禦端主程式入口。"""

from __future__ import annotations

import argparse
from pathlib import Path
import random

from blue_team.collector import KeyEvent, KeyboardCollector
from blue_team.detector import KeystrokeAnalyzer
from blue_team.guard import ResponseGuard


def run_dry_run_demo(analyzer: KeystrokeAnalyzer, guard: ResponseGuard) -> None:
    """以合成按鍵序列驗證真人打字與模擬 Pico 2 W 等距快速注入的偵測差異。"""
    rng = random.Random(42)
    ts = 1000.0

    print("=== [1/2] 模擬真人打字時序 (自然變異) ===")
    for i in range(15):
        vk = 0x41 + (i % 26)
        analyzer.process_event(KeyEvent(vk, 0, "down", ts))
        ts += rng.uniform(65.0, 130.0)  # 真人 Dwell Time
        res = analyzer.process_event(KeyEvent(vk, 0, "up", ts))
        ts += rng.uniform(90.0, 240.0)  # 真人 Flight Time
    print(
        f"真人測試結果: anomalous={res.is_anomalous}, reason={res.reason}, "
        f"mean_flight={res.mean_flight_ms:.2f}ms, std_flight={res.std_flight_ms:.2f}ms\n"
    )

    print("=== [2/2] 模擬 Pico 2 W HID 自動化快速注入時序 ===")
    hid_analyzer = KeystrokeAnalyzer(window_size=analyzer.window_size)
    for i in range(15):
        vk = 0x41 + (i % 26)
        hid_analyzer.process_event(KeyEvent(vk, 0, "down", ts))
        ts += 8.0  # 微控制器極短按壓
        res = hid_analyzer.process_event(KeyEvent(vk, 0, "up", ts))
        guard.handle_detection(res)
        ts += 10.0  # 微控制器固定極短間隔


def main() -> None:
    parser = argparse.ArgumentParser(
        description="智慧醫療終端 HID 按鍵行為防禦系統 (Blue Team)"
    )
    parser.add_argument(
        "--mode",
        choices=["dry-run", "monitor"],
        default="dry-run",
        help="dry-run: 執行合成時序自我測試；monitor: 啟動 Windows 鍵盤 Hook 即時監控",
    )
    parser.add_argument(
        "--auto-lock",
        action="store_true",
        help="於 monitor 模式下偵測到異常時實際呼叫 LockWorkStation 鎖定螢幕（開發測試請謹慎開啟）",
    )
    args = parser.parse_args()

    analyzer = KeystrokeAnalyzer()
    guard = ResponseGuard(
        enable_auto_lock=args.auto_lock,
        log_path=Path("logs/defense_alerts.log"),
    )

    if args.mode == "dry-run":
        run_dry_run_demo(analyzer, guard)
        return

    print(
        f"[*] 啟動 Windows Keyboard Hook 監控中 (auto_lock={args.auto_lock})，按 Ctrl+C 結束..."
    )

    def _on_key_event(event: KeyEvent) -> bool:
        result = analyzer.process_event(event)
        return guard.handle_detection(result)

    collector = KeyboardCollector(on_event=_on_key_event)
    try:
        collector.start()
    except KeyboardInterrupt:
        collector.stop()
        print("\n[*] 已停止監控。")


if __name__ == "__main__":
    main()

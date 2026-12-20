"""智慧醫療終端防禦端主程式入口。"""

from __future__ import annotations

import argparse
from pathlib import Path
import random

from blue_team.collector import (
    KeyEvent,
    KeyboardCollector,
    KeystrokeRecorder,
    UsbHidDevice,
    UsbWhitelist,
    UsbWhitelistMonitor,
    find_non_whitelisted_present_devices,
)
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
        choices=["dry-run", "monitor", "record", "init-whitelist"],
        default="dry-run",
        help=(
            "dry-run: 執行合成時序自我測試；"
            "monitor: 啟動 Layer 1 USB 白名單與 Layer 2 鍵盤 Hook 雙層監控；"
            "record: 錄製按鍵時序資料集至 CSV（不攔截按鍵）；"
            "init-whitelist: 掃描目前連線之合法 USB HID 裝置並建立白名單 JSON"
        ),
    )
    parser.add_argument(
        "--whitelist",
        default="blue_team/config/usb_whitelist.json",
        help="USB HID 白名單 JSON 路徑（預設 blue_team/config/usb_whitelist.json）",
    )
    parser.add_argument(
        "--disable-usb-monitor",
        action="store_true",
        help="於 monitor 模式下停用 Layer 1 USB HID 白名單監控",
    )
    parser.add_argument(
        "--strict-usb-lock",
        action="store_true",
        help="於 monitor 模式下偵測到未授權 USB HID 插入時立即呼叫 LockWorkStation()",
    )
    parser.add_argument(
        "--auto-lock",
        action="store_true",
        help="於 monitor 模式下偵測到異常時實際呼叫 LockWorkStation 鎖定螢幕（開發測試請謹慎開啟）",
    )
    parser.add_argument(
        "--label",
        default="human_normal",
        help="record 模式的資料來源標記（例如 human_normal、human_fast、pico2w_fast、pico2w_jitter）",
    )
    parser.add_argument(
        "--output-dir",
        default="data/raw",
        help="record 模式的 CSV 輸出目錄（預設 data/raw）",
    )
    parser.add_argument(
        "--anonymize-keys",
        action="store_true",
        help="record 模式下將 vk_code 與 scan_code 去識別化為 0，僅保留時序特徵",
    )
    parser.add_argument(
        "--start-paused",
        action="store_true",
        help="record 模式下啟動時先暫停，待就定位後按 F9 開始/暫停錄製",
    )
    args = parser.parse_args()

    if args.mode == "init-whitelist":
        whitelist_path = Path(args.whitelist)
        whitelist, allowed, excluded = UsbWhitelist.save_from_current_devices(
            whitelist_path
        )
        print(f"[*] 已建立 USB HID 白名單：{whitelist_path}")
        print(f"    高風險 VID 黑名單：{sorted(whitelist.high_risk_vids)}")
        print(f"    已加入白名單裝置 ({len(allowed)} 台)：")
        if allowed:
            for dev in allowed:
                print(f"      - {dev.vid_pid}")
        else:
            print("      （未偵測到其他 USB HID 裝置，將僅依高風險 VID 規則運作）")
        if excluded:
            print(f"    已自動排除高風險裝置 ({len(excluded)} 台)：")
            for dev in excluded:
                print(f"      - {dev.vid_pid}")
        return

    if args.mode == "record":
        recorder = KeystrokeRecorder(
            label=args.label,
            output_dir=Path(args.output_dir),
            anonymize_keys=args.anonymize_keys,
            start_paused=args.start_paused,
        )
        print(f"[*] 啟動按鍵時序資料採集模式 (label={args.label})")
        print(f"[*] 輸出檔案：{recorder.file_path}")
        print(
            "[!] 隱私提醒：僅限輸入固定公開測試文本或執行測試腳本，"
            "切勿輸入密碼或個人敏感資訊。"
        )
        initial_state = "暫停中（就定位後按 F9 開始）" if args.start_paused else "錄製中"
        print(
            f"[*] 目前狀態：{initial_state} | 只記錄、不偵測也不攔截按鍵；"
            "隨時可按 F9 開始/暫停，完成後按 Ctrl+C 結束並查看統計摘要..."
        )
        collector = KeyboardCollector(on_event=recorder.record_event)
        try:
            collector.start()
        except KeyboardInterrupt:
            collector.stop()
        finally:
            summary = recorder.close()
            print("\n[*] 錄製結束，統計摘要：")
            print(f"    檔案路徑   : {summary['file_path']}")
            print(f"    事件總數   : {summary['event_count']}")
            print(
                f"    Dwell Time : n={summary['dwell_count']}, "
                f"mean={summary['mean_dwell_ms']:.2f}ms, "
                f"std={summary['std_dwell_ms']:.2f}ms"
            )
            print(
                f"    Flight Time: n={summary['flight_count']}, "
                f"mean={summary['mean_flight_ms']:.2f}ms, "
                f"std={summary['std_flight_ms']:.2f}ms"
            )
        return

    analyzer = KeystrokeAnalyzer()
    guard = ResponseGuard(
        enable_auto_lock=args.auto_lock,
        log_path=Path("logs/defense_alerts.log"),
    )

    if args.mode == "dry-run":
        run_dry_run_demo(analyzer, guard)
        return

    print(
        f"[*] 啟動 Windows Keyboard Hook 監控中 "
        f"(auto_lock={args.auto_lock}, strict_usb_lock={args.strict_usb_lock})，按 Ctrl+C 結束..."
    )

    usb_monitor: UsbWhitelistMonitor | None = None
    whitelist: UsbWhitelist | None = None
    whitelist_path = Path(args.whitelist)
    if args.disable_usb_monitor:
        print("[*] 已停用 Layer 1 USB HID 白名單監控。")
    elif whitelist_path.exists():
        whitelist = UsbWhitelist.load(whitelist_path)
        print(
            f"[*] 已啟動 Layer 1 USB HID 白名單監控：{whitelist_path} "
            f"(允許 {len(whitelist.allowed_vid_pids)} 台, "
            f"黑名單 {len(whitelist.blacklisted_vid_pids)} 台, "
            f"高風險 VID={sorted(whitelist.high_risk_vids)})"
        )

        def _on_unauthorized_usb(device: UsbHidDevice, reason: str) -> None:
            guard.handle_usb_alert(
                device, reason, strict_lock=args.strict_usb_lock
            )
            analyzer.set_high_alert(True, alert_window_size=6)

        usb_monitor = UsbWhitelistMonitor(
            whitelist=whitelist,
            on_unauthorized=_on_unauthorized_usb,
        )
        usb_monitor.start()
    else:
        print(
            f"[!] 找不到白名單檔案 {whitelist_path}，僅啟用 Layer 2 按鍵行為偵測。"
            "（請先執行 python -m blue_team.main --mode init-whitelist 建立白名單）"
        )

    def _on_key_event(event: KeyEvent) -> bool:
        result = analyzer.process_event(event)
        should_block = guard.handle_detection(result)
        if result.is_anomalous and whitelist is not None:
            for dev in find_non_whitelisted_present_devices(whitelist):
                if whitelist.blacklist_device(dev):
                    guard.handle_auto_blacklist(dev)
        return should_block

    collector = KeyboardCollector(on_event=_on_key_event)
    try:
        collector.start()
    except KeyboardInterrupt:
        collector.stop()
        print("\n[*] 已停止監控。")
    finally:
        if usb_monitor is not None:
            usb_monitor.stop()


if __name__ == "__main__":
    main()

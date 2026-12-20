"""偵測到異常 HID 注入時的告警與自動鎖定處置器。"""

from __future__ import annotations

import ctypes
import logging
from pathlib import Path
import sys

from blue_team.collector.usb_whitelist import UsbHidDevice
from blue_team.detector.keystroke_analyzer import DetectionResult


class ResponseGuard:
    """負責記錄資安事件並在啟用防護時鎖定 Windows 工作站。"""

    def __init__(
        self,
        enable_auto_lock: bool = False,
        log_path: Path | None = None,
    ) -> None:
        self.enable_auto_lock = enable_auto_lock
        self._logger = logging.getLogger("blue_team.guard")
        if not self._logger.handlers:
            self._logger.setLevel(logging.INFO)
            formatter = logging.Formatter(
                "%(asctime)s [%(levelname)s] %(message)s"
            )
            stream_handler = logging.StreamHandler(sys.stdout)
            stream_handler.setFormatter(formatter)
            self._logger.addHandler(stream_handler)

            if log_path is not None:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                file_handler = logging.FileHandler(log_path, encoding="utf-8")
                file_handler.setFormatter(formatter)
                self._logger.addHandler(file_handler)

    def handle_detection(self, result: DetectionResult) -> bool:
        """
        處理偵測結果。
        :return: 若為 True，通知 Collector 攔截後續按鍵事件。
        """
        if not result.is_anomalous:
            return False

        self._logger.warning(
            "偵測到疑似 BadUSB / Pico 2 W HID 注入！原因：%s | "
            "mean_dwell=%.2fms, std_dwell=%.2fms, "
            "mean_flight=%.2fms, std_flight=%.2fms, unique_ratio=%.2f",
            result.reason,
            result.mean_dwell_ms,
            result.std_dwell_ms,
            result.mean_flight_ms,
            result.std_flight_ms,
            result.unique_key_ratio,
        )

        if self.enable_auto_lock and sys.platform == "win32":
            self._logger.warning("觸發智慧醫療終端保護機制：執行 LockWorkStation()")
            ctypes.windll.user32.LockWorkStation()

        return True

    def handle_usb_alert(
        self,
        device: UsbHidDevice,
        reason: str,
        strict_lock: bool = False,
    ) -> None:
        """處理 Layer 1 未授權 USB HID 裝置插入告警。"""
        if reason == "blacklisted_vid_pid":
            reason_text = "命中前科黑名單硬體（曾觸發異常 HID 注入）"
        elif reason == "high_risk_vid":
            reason_text = "命中高風險 VID（如 Raspberry Pi Pico 2 W）"
        else:
            reason_text = "不在授權 USB HID 白名單內"

        self._logger.warning(
            "[USB 白名單告警] 偵測到未授權 USB HID 裝置接入！裝置=%s | "
            "原因：%s (%s) | 已通知 Layer 2 進入高警戒模式（判定視窗收緊為 6 鍵）",
            device.vid_pid,
            reason_text,
            reason,
        )
        should_lock_now = strict_lock or (
            reason == "blacklisted_vid_pid" and self.enable_auto_lock
        )
        if should_lock_now and sys.platform == "win32":
            lock_label = (
                "USB 黑名單即時阻斷"
                if reason == "blacklisted_vid_pid"
                else "USB 白名單嚴格模式"
            )
            self._logger.warning(
                "[%s] 觸發即時鎖定：執行 LockWorkStation()",
                lock_label,
            )
            ctypes.windll.user32.LockWorkStation()

    def handle_auto_blacklist(self, device: UsbHidDevice) -> None:
        """記錄異常 HID 裝置已被自動寫入持久化黑名單。"""
        self._logger.warning(
            "[自動黑名單] 已將異常 USB HID 裝置 %s 加入持久化黑名單！"
            "下次重新接入時將立即告警（啟用 --auto-lock 時直接鎖屏）。",
            device.vid_pid,
        )

"""按鍵時序資料集採集模組 (Recorder)。"""

from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path
import statistics

from .keyboard_hook import KeyEvent


class KeystrokeRecorder:
    """將按鍵事件寫入符合 data/README.md 規範的 CSV，並於結束時輸出時序統計摘要。"""

    FIELDNAMES = [
        "session_id",
        "source_label",
        "vk_code",
        "scan_code",
        "event_type",
        "timestamp_ms",
        "is_software_injected",
    ]

    def __init__(
        self,
        label: str,
        output_dir: Path = Path("data/raw"),
        anonymize_keys: bool = False,
        start_paused: bool = False,
        toggle_vk: int = 0x78,  # Windows VK_F9
    ) -> None:
        self.label = label
        self.output_dir = Path(output_dir)
        self.anonymize_keys = anonymize_keys
        self.toggle_vk = toggle_vk
        self._recording = not start_paused
        self._toggle_pressed = False

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.session_id = f"{label}_{timestamp}"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.file_path = self.output_dir / f"{self.session_id}.csv"

        self._file = self.file_path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, fieldnames=self.FIELDNAMES)
        self._writer.writeheader()
        self._file.flush()

        self._event_count = 0
        self._active_downs: dict[int, float] = {}
        self._last_up_ts: float | None = None
        self._dwell_times: list[float] = []
        self._flight_times: list[float] = []
        self._closed = False

    def record_event(self, event: KeyEvent) -> bool:
        """記錄單一按鍵事件；永遠回傳 False（不攔截按鍵）。"""
        if self._closed:
            return False

        if event.vk_code == self.toggle_vk:
            if event.event_type == "down" and not self._toggle_pressed:
                self._toggle_pressed = True
                self._recording = not self._recording
                self._active_downs.clear()
                self._last_up_ts = None
                state = "[RECORDING] 開始/繼續錄製" if self._recording else "[PAUSED] 已暫停錄製"
                print(f"\n{state}")
            elif event.event_type == "up":
                self._toggle_pressed = False
            return False

        if not self._recording:
            return False

        if event.event_type == "down":
            if event.vk_code not in self._active_downs:
                self._active_downs[event.vk_code] = event.timestamp_ms
                if self._last_up_ts is not None:
                    flight_ms = event.timestamp_ms - self._last_up_ts
                    # 保留負值以觀察 Rollover（重疊按鍵），僅排除超過 2000ms 的長停頓
                    if flight_ms <= 2000.0:
                        self._flight_times.append(flight_ms)
        elif event.event_type == "up":
            down_ts = self._active_downs.pop(event.vk_code, None)
            if down_ts is not None:
                dwell_ms = max(0.0, event.timestamp_ms - down_ts)
                self._dwell_times.append(dwell_ms)
            self._last_up_ts = event.timestamp_ms

        vk_out = 0 if self.anonymize_keys else event.vk_code
        scan_out = 0 if self.anonymize_keys else event.scan_code

        self._writer.writerow(
            {
                "session_id": self.session_id,
                "source_label": self.label,
                "vk_code": vk_out,
                "scan_code": scan_out,
                "event_type": event.event_type,
                "timestamp_ms": f"{event.timestamp_ms:.4f}",
                "is_software_injected": event.is_software_injected,
            }
        )
        self._file.flush()
        self._event_count += 1
        return False

    def close(self) -> dict[str, float | int | str]:
        """關閉輸出檔案並回傳本次錄製之統計摘要。"""
        if not self._closed:
            self._file.flush()
            self._file.close()
            self._closed = True

        dwell_count = len(self._dwell_times)
        flight_count = len(self._flight_times)

        mean_dwell = (
            statistics.fmean(self._dwell_times) if dwell_count >= 1 else 0.0
        )
        std_dwell = (
            statistics.stdev(self._dwell_times) if dwell_count >= 2 else 0.0
        )
        mean_flight = (
            statistics.fmean(self._flight_times) if flight_count >= 1 else 0.0
        )
        std_flight = (
            statistics.stdev(self._flight_times) if flight_count >= 2 else 0.0
        )

        return {
            "file_path": str(self.file_path),
            "event_count": self._event_count,
            "dwell_count": dwell_count,
            "mean_dwell_ms": mean_dwell,
            "std_dwell_ms": std_dwell,
            "flight_count": flight_count,
            "mean_flight_ms": mean_flight,
            "std_flight_ms": std_flight,
        }

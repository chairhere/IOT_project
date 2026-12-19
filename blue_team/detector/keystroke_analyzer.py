"""Dwell Time / Flight Time 特徵計算與基礎統計規則偵測器骨架。"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import statistics

from blue_team.collector.keyboard_hook import KeyEvent


@dataclass(frozen=True)
class DetectionResult:
    """滑動視窗偵測結果。"""

    is_anomalous: bool
    reason: str
    sample_count: int
    mean_dwell_ms: float = 0.0
    std_flight_ms: float = 0.0
    mean_flight_ms: float = 0.0


class KeystrokeAnalyzer:
    """
    計算滑動視窗內的按鍵時序特徵：
    - Dwell Time (Hold Time): 同一鍵按下 (down) 到放開 (up) 的毫秒數
    - Flight Time: 前一鍵放開 (up) 到下一鍵按下 (down) 的毫秒數

    Pico 2 W 等微控制器 HID 注入在預設或固定延遲下，通常呈現極短且標準差極低的時序分佈。
    """

    def __init__(
        self,
        window_size: int = 12,
        min_mean_flight_ms: float = 25.0,
        min_flight_std_ms: float = 6.0,
    ) -> None:
        self.window_size = window_size
        self.min_mean_flight_ms = min_mean_flight_ms
        self.min_flight_std_ms = min_flight_std_ms

        self._active_downs: dict[int, float] = {}
        self._last_up_ts: float | None = None
        self._dwell_window: deque[float] = deque(maxlen=window_size)
        self._flight_window: deque[float] = deque(maxlen=window_size)

    def process_event(self, event: KeyEvent) -> DetectionResult:
        """更新按鍵事件並評估目前滑動視窗是否符合自動化 HID 注入特徵。"""
        if event.event_type == "down":
            if event.vk_code not in self._active_downs:
                self._active_downs[event.vk_code] = event.timestamp_ms
                if self._last_up_ts is not None:
                    flight_ms = event.timestamp_ms - self._last_up_ts
                    if 0.0 <= flight_ms <= 2000.0:
                        self._flight_window.append(flight_ms)
        elif event.event_type == "up":
            down_ts = self._active_downs.pop(event.vk_code, None)
            if down_ts is not None:
                dwell_ms = max(0.0, event.timestamp_ms - down_ts)
                self._dwell_window.append(dwell_ms)
            self._last_up_ts = event.timestamp_ms

        return self.evaluate()

    def evaluate(self) -> DetectionResult:
        """根據目前視窗樣本進行統計規則判定（後續可擴充替換為 ML 模型）。"""
        n = len(self._flight_window)
        if n < self.window_size:
            return DetectionResult(
                is_anomalous=False,
                reason="collecting_baseline_window",
                sample_count=n,
            )

        mean_dwell = (
            statistics.fmean(self._dwell_window) if self._dwell_window else 0.0
        )
        mean_flight = statistics.fmean(self._flight_window)
        std_flight = (
            statistics.stdev(self._flight_window) if n >= 2 else 0.0
        )

        if mean_flight < self.min_mean_flight_ms:
            return DetectionResult(
                is_anomalous=True,
                reason=(
                    f"高頻率輸入異常 (平均 Flight Time={mean_flight:.2f}ms "
                    f"< {self.min_mean_flight_ms:.2f}ms)"
                ),
                sample_count=n,
                mean_dwell_ms=mean_dwell,
                std_flight_ms=std_flight,
                mean_flight_ms=mean_flight,
            )

        if std_flight < self.min_flight_std_ms:
            return DetectionResult(
                is_anomalous=True,
                reason=(
                    f"機械式等距時序異常 (Flight Time 標準差={std_flight:.2f}ms "
                    f"< {self.min_flight_std_ms:.2f}ms)"
                ),
                sample_count=n,
                mean_dwell_ms=mean_dwell,
                std_flight_ms=std_flight,
                mean_flight_ms=mean_flight,
            )

        return DetectionResult(
            is_anomalous=False,
            reason="normal_human_typing",
            sample_count=n,
            mean_dwell_ms=mean_dwell,
            std_flight_ms=std_flight,
            mean_flight_ms=mean_flight,
        )

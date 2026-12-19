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
    std_dwell_ms: float = 0.0
    std_flight_ms: float = 0.0
    mean_flight_ms: float = 0.0
    unique_key_ratio: float = 0.0


class KeystrokeAnalyzer:
    """
    計算滑動視窗內的按鍵時序特徵：
    - Dwell Time (Hold Time): 同一鍵按下 (down) 到放開 (up) 的毫秒數
    - Flight Time: 前一鍵放開 (up) 到下一鍵按下 (down) 的毫秒數
    - Unique Key Ratio: 視窗內不重複按鍵比例（用來區分音遊連打少數鍵與注入指令）

    依實測資料採多維度聯合規則，避免只看單一速度指標導致高速打字／音遊誤報。
    """

    def __init__(
        self,
        window_size: int = 12,
        max_robotic_mean_dwell_ms: float = 35.0,
        max_robotic_std_dwell_ms: float = 15.0,
        max_fast_mean_flight_ms: float = 30.0,
        max_fast_std_flight_ms: float = 12.0,
        max_fast_mean_dwell_ms: float = 55.0,
        min_mech_std_flight_ms: float = 6.0,
        min_mech_std_dwell_ms: float = 8.0,
        min_unique_key_ratio: float = 0.35,
    ) -> None:
        self.window_size = window_size
        self.max_robotic_mean_dwell_ms = max_robotic_mean_dwell_ms
        self.max_robotic_std_dwell_ms = max_robotic_std_dwell_ms
        self.max_fast_mean_flight_ms = max_fast_mean_flight_ms
        self.max_fast_std_flight_ms = max_fast_std_flight_ms
        self.max_fast_mean_dwell_ms = max_fast_mean_dwell_ms
        self.min_mech_std_flight_ms = min_mech_std_flight_ms
        self.min_mech_std_dwell_ms = min_mech_std_dwell_ms
        self.min_unique_key_ratio = min_unique_key_ratio

        self._active_downs: dict[int, float] = {}
        self._last_up_ts: float | None = None
        self._dwell_window: deque[float] = deque(maxlen=window_size)
        self._flight_window: deque[float] = deque(maxlen=window_size)
        self._vk_window: deque[int] = deque(maxlen=window_size)
        self._high_alert: bool = False
        self._alert_window_size: int = 6

    @property
    def effective_window_size(self) -> int:
        """目前生效的最小判定視窗大小（Layer 1 高警戒模式下自動收緊）。"""
        if self._high_alert:
            return min(self.window_size, self._alert_window_size)
        return self.window_size

    def set_high_alert(
        self, enabled: bool, alert_window_size: int = 6
    ) -> None:
        """
        由 Layer 1 USB HID 白名單監控聯動呼叫。
        啟用高警戒模式時，將判定所需的最小視窗收緊至 alert_window_size（預設 6 鍵）。
        """
        self._high_alert = enabled
        self._alert_window_size = max(2, alert_window_size)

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
                if dwell_ms <= 2000.0:
                    self._dwell_window.append(dwell_ms)
                    self._vk_window.append(event.vk_code)
            self._last_up_ts = event.timestamp_ms

        return self.evaluate()

    def evaluate(self) -> DetectionResult:
        """根據目前視窗樣本進行多維度統計規則判定（後續可擴充替換為 ML 模型）。"""
        req = self.effective_window_size
        n_dwell = len(self._dwell_window)
        n_flight = len(self._flight_window)
        if n_dwell < req or n_flight < req:
            return DetectionResult(
                is_anomalous=False,
                reason="collecting_baseline_window",
                sample_count=min(n_dwell, n_flight),
            )

        # 高警戒模式下聚焦最新 req 筆事件，避免混入先前正常打字樣本而延遲攔截
        if self._high_alert:
            dwell_vals = list(self._dwell_window)[-req:]
            flight_vals = list(self._flight_window)[-req:]
            vk_vals = list(self._vk_window)[-req:]
        else:
            dwell_vals = list(self._dwell_window)
            flight_vals = list(self._flight_window)
            vk_vals = list(self._vk_window)

        mean_dwell = statistics.fmean(dwell_vals)
        std_dwell = (
            statistics.stdev(dwell_vals) if len(dwell_vals) >= 2 else 0.0
        )
        mean_flight = statistics.fmean(flight_vals)
        std_flight = (
            statistics.stdev(flight_vals) if len(flight_vals) >= 2 else 0.0
        )
        unique_key_ratio = (
            len(set(vk_vals)) / len(vk_vals) if vk_vals else 0.0
        )
        sample_count = len(flight_vals)

        # 規則 A：非人類超短且穩定的按壓停留時間
        if (
            mean_dwell < self.max_robotic_mean_dwell_ms
            and std_dwell < self.max_robotic_std_dwell_ms
        ):
            return DetectionResult(
                is_anomalous=True,
                reason=(
                    f"非人類超短停留時間異常 (mean_dwell={mean_dwell:.2f}ms "
                    f"< {self.max_robotic_mean_dwell_ms:.2f}ms, "
                    f"std_dwell={std_dwell:.2f}ms < {self.max_robotic_std_dwell_ms:.2f}ms)"
                ),
                sample_count=sample_count,
                mean_dwell_ms=mean_dwell,
                std_dwell_ms=std_dwell,
                std_flight_ms=std_flight,
                mean_flight_ms=mean_flight,
                unique_key_ratio=unique_key_ratio,
            )

        # 規則 B：高速且低變異之機械式注入（排除真人高速／音遊高 dwell 與高變異）
        if (
            mean_flight < self.max_fast_mean_flight_ms
            and std_flight < self.max_fast_std_flight_ms
            and mean_dwell < self.max_fast_mean_dwell_ms
        ):
            return DetectionResult(
                is_anomalous=True,
                reason=(
                    f"高速低變異機械注入異常 (mean_flight={mean_flight:.2f}ms, "
                    f"std_flight={std_flight:.2f}ms, mean_dwell={mean_dwell:.2f}ms)"
                ),
                sample_count=sample_count,
                mean_dwell_ms=mean_dwell,
                std_dwell_ms=std_dwell,
                std_flight_ms=std_flight,
                mean_flight_ms=mean_flight,
                unique_key_ratio=unique_key_ratio,
            )

        # 規則 C：等距慢速機械節奏（搭配按鍵多樣性排除重複按同鍵情境）
        if (
            std_flight < self.min_mech_std_flight_ms
            and std_dwell < self.min_mech_std_dwell_ms
            and unique_key_ratio >= self.min_unique_key_ratio
        ):
            return DetectionResult(
                is_anomalous=True,
                reason=(
                    f"等距慢速機械節奏異常 (std_flight={std_flight:.2f}ms, "
                    f"std_dwell={std_dwell:.2f}ms, unique_ratio={unique_key_ratio:.2f})"
                ),
                sample_count=sample_count,
                mean_dwell_ms=mean_dwell,
                std_dwell_ms=std_dwell,
                std_flight_ms=std_flight,
                mean_flight_ms=mean_flight,
                unique_key_ratio=unique_key_ratio,
            )

        return DetectionResult(
            is_anomalous=False,
            reason="normal_human_typing",
            sample_count=sample_count,
            mean_dwell_ms=mean_dwell,
            std_dwell_ms=std_dwell,
            std_flight_ms=std_flight,
            mean_flight_ms=mean_flight,
            unique_key_ratio=unique_key_ratio,
        )

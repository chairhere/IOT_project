"""Layer 1：USB HID 裝置 VID/PID 白名單監控模組（僅使用 Windows 內建 cfgmgr32.dll）。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import json
from pathlib import Path
import re
import sys
import threading
from typing import Callable

CM_GETIDLIST_FILTER_ENUMERATOR = 0x00000001
CM_GETIDLIST_FILTER_PRESENT = 0x00000100
CR_SUCCESS = 0x00000000

_VID_PID_RE = re.compile(
    r"VID_([0-9A-Fa-f]{4})&PID_([0-9A-Fa-f]{4})", re.IGNORECASE
)

DEFAULT_WHITELIST_PATH = Path("blue_team/config/usb_whitelist.json")
DEFAULT_HIGH_RISK_VIDS = ("239a",)  # Raspberry Pi Pico / Pico 2 W


@dataclass(frozen=True)
class UsbHidDevice:
    """代表一個目前連線中的 USB HID 裝置。"""

    vid: str
    pid: str
    device_id: str

    @property
    def vid_pid(self) -> str:
        return f"VID_{self.vid.upper()}&PID_{self.pid.upper()}"


def _configure_cfgmgr32(cfgmgr32: ctypes.WinDLL) -> None:
    """宣告 Windows cfgmgr32 函式之 64 位元參數與回傳型別。"""
    cfgmgr32.CM_Get_Device_ID_List_SizeW.argtypes = [
        ctypes.POINTER(wintypes.ULONG),
        wintypes.LPCWSTR,
        wintypes.ULONG,
    ]
    cfgmgr32.CM_Get_Device_ID_List_SizeW.restype = wintypes.ULONG

    cfgmgr32.CM_Get_Device_ID_ListW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.ULONG,
        wintypes.ULONG,
    ]
    cfgmgr32.CM_Get_Device_ID_ListW.restype = wintypes.ULONG


def enumerate_present_hid_devices() -> list[UsbHidDevice]:
    """
    列舉目前系統上已連線之 USB HID 裝置並依 (VID, PID) 去重。
    非 Windows 平台回傳空串列。
    """
    if sys.platform != "win32":
        return []

    cfgmgr32 = ctypes.windll.cfgmgr32
    _configure_cfgmgr32(cfgmgr32)
    flags = CM_GETIDLIST_FILTER_ENUMERATOR | CM_GETIDLIST_FILTER_PRESENT

    buf_len = wintypes.ULONG(0)
    rc = cfgmgr32.CM_Get_Device_ID_List_SizeW(
        ctypes.byref(buf_len), "HID", flags
    )
    if rc != CR_SUCCESS or buf_len.value == 0:
        return []

    buf = ctypes.create_unicode_buffer(buf_len.value)
    rc2 = cfgmgr32.CM_Get_Device_ID_ListW("HID", buf, buf_len.value, flags)
    if rc2 != CR_SUCCESS:
        return []

    raw_text = ctypes.wstring_at(buf, buf_len.value)
    seen: dict[tuple[str, str], UsbHidDevice] = {}
    for device_id in raw_text.split("\x00"):
        if not device_id:
            continue
        match = _VID_PID_RE.search(device_id)
        if not match:
            continue
        vid = match.group(1).upper()
        pid = match.group(2).upper()
        key = (vid, pid)
        if key not in seen:
            seen[key] = UsbHidDevice(vid=vid, pid=pid, device_id=device_id)

    return sorted(seen.values(), key=lambda d: d.vid_pid)


class UsbWhitelist:
    """管理 USB HID 裝置 VID/PID 白名單、高風險 VID 與持久化自動黑名單。"""

    def __init__(
        self,
        allowed_vid_pids: set[str] | None = None,
        high_risk_vids: set[str] | None = None,
        blacklisted_vid_pids: set[str] | None = None,
        source_path: Path | None = None,
    ) -> None:
        self.allowed_vid_pids = {
            item.upper() for item in (allowed_vid_pids or set())
        }
        self.high_risk_vids = {
            item.upper()
            for item in (
                high_risk_vids
                if high_risk_vids is not None
                else set(DEFAULT_HIGH_RISK_VIDS)
            )
        }
        self.blacklisted_vid_pids = {
            item.upper() for item in (blacklisted_vid_pids or set())
        }
        self.source_path = Path(source_path) if source_path is not None else None
        self._lock = threading.Lock()

    @classmethod
    def load(cls, path: Path = DEFAULT_WHITELIST_PATH) -> "UsbWhitelist":
        """從 JSON 檔案載入白名單與黑名單設定（相容無 blacklisted_vid_pids 之舊檔）。"""
        file_path = Path(path)
        data = json.loads(file_path.read_text(encoding="utf-8"))
        return cls(
            allowed_vid_pids=set(data.get("allowed_vid_pids", [])),
            high_risk_vids=set(
                data.get("high_risk_vids", list(DEFAULT_HIGH_RISK_VIDS))
            ),
            blacklisted_vid_pids=set(data.get("blacklisted_vid_pids", [])),
            source_path=file_path,
        )

    def save(self, path: Path | None = None) -> None:
        """將目前白名單與黑名單設定持久化寫回 JSON 檔案。"""
        target = Path(path) if path is not None else self.source_path
        if target is None:
            return
        with self._lock:
            target.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "allowed_vid_pids": sorted(self.allowed_vid_pids),
                "high_risk_vids": sorted(self.high_risk_vids),
                "blacklisted_vid_pids": sorted(self.blacklisted_vid_pids),
            }
            target.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )
            self.source_path = target

    @classmethod
    def save_from_current_devices(
        cls,
        path: Path = DEFAULT_WHITELIST_PATH,
        high_risk_vids: tuple[str, ...] = DEFAULT_HIGH_RISK_VIDS,
    ) -> tuple["UsbWhitelist", list[UsbHidDevice], list[UsbHidDevice]]:
        """
        掃描目前連線的合法 HID 裝置存為白名單 JSON。
        自動排除屬於 high_risk_vids 的裝置，避免誤將測試板加入白名單。
        """
        risk_set = {v.upper() for v in high_risk_vids}
        present = enumerate_present_hid_devices()
        allowed_devices: list[UsbHidDevice] = []
        excluded_devices: list[UsbHidDevice] = []

        for dev in present:
            if dev.vid.upper() in risk_set:
                excluded_devices.append(dev)
            else:
                allowed_devices.append(dev)

        out_path = Path(path)
        whitelist = cls(
            allowed_vid_pids={d.vid_pid for d in allowed_devices},
            high_risk_vids=risk_set,
            blacklisted_vid_pids=set(),
            source_path=out_path,
        )
        whitelist.save(out_path)
        return whitelist, allowed_devices, excluded_devices

    def blacklist_device(self, device: UsbHidDevice) -> bool:
        """
        將觸發異常行為的未授權 USB HID 裝置寫入持久化黑名單。
        防誤殺保護：拒絕將已授權白名單裝置自動拉黑。
        :return: True 代表本次新增並寫入黑名單；False 代表受白名單保護或已在黑名單內。
        """
        vid_pid = device.vid_pid
        if vid_pid in self.allowed_vid_pids:
            return False
        if vid_pid in self.blacklisted_vid_pids:
            return False
        self.blacklisted_vid_pids.add(vid_pid)
        self.save()
        return True

    def is_authorized(self, device: UsbHidDevice) -> tuple[bool, str]:
        """檢查單一 USB HID 裝置是否授權，回傳 (是否允許, 判定原因代碼)。"""
        if device.vid_pid in self.blacklisted_vid_pids:
            return False, "blacklisted_vid_pid"
        if device.vid.upper() in self.high_risk_vids:
            return False, "high_risk_vid"
        if device.vid_pid not in self.allowed_vid_pids:
            return False, "not_in_whitelist"
        return True, "whitelisted"


def find_non_whitelisted_present_devices(
    whitelist: UsbWhitelist,
) -> list[UsbHidDevice]:
    """列出目前連線中不在白名單 allowed_vid_pids 內的所有 USB HID 裝置。"""
    return [
        dev
        for dev in enumerate_present_hid_devices()
        if dev.vid_pid not in whitelist.allowed_vid_pids
    ]


class UsbWhitelistMonitor:
    """背景輪詢 USB HID 裝置列表，於偵測到未授權裝置時觸發告警回呼。"""

    def __init__(
        self,
        whitelist: UsbWhitelist,
        on_unauthorized: Callable[[UsbHidDevice, str], None],
        poll_interval_s: float = 0.5,
    ) -> None:
        self.whitelist = whitelist
        self._on_unauthorized = on_unauthorized
        self.poll_interval_s = poll_interval_s

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._active_unauthorized: set[str] = set()

    def _scan_once(self) -> None:
        devices = enumerate_present_hid_devices()
        current_unauthorized: set[str] = set()

        for dev in devices:
            allowed, reason = self.whitelist.is_authorized(dev)
            if not allowed:
                current_unauthorized.add(dev.vid_pid)
                if dev.vid_pid not in self._active_unauthorized:
                    self._on_unauthorized(dev, reason)

        # 裝置拔除後自集合移除，下次重新插入時可再次觸發告警
        self._active_unauthorized = current_unauthorized

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._scan_once()
            except Exception:
                # 避免單次列舉異常中斷背景監控執行緒
                pass
            self._stop_event.wait(self.poll_interval_s)

    def start(self) -> None:
        """啟動背景 USB HID 白名單監控執行緒。"""
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._active_unauthorized.clear()
        self._thread = threading.Thread(
            target=self._run_loop, name="usb-whitelist-monitor", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        """停止背景監控執行緒。"""
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        self._thread = None

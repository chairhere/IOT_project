"""Windows Low-Level Keyboard Hook (WH_KEYBOARD_LL) 事件擷取骨架。"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import time
from typing import Callable

WH_KEYBOARD_LL = 13
WM_KEYDOWN = 0x0100
WM_KEYUP = 0x0101
WM_SYSKEYDOWN = 0x0104
WM_SYSKEYUP = 0x0105
LLKHF_INJECTED = 0x00000010
PM_REMOVE = 0x0001
QS_ALLINPUT = 0x04FF


@dataclass(frozen=True)
class KeyEvent:
    """單一按鍵事件結構（供特徵分析與資料集採集共用）。"""

    vk_code: int
    scan_code: int
    event_type: str  # "down" | "up"
    timestamp_ms: float
    is_software_injected: bool = False


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("vkCode", wintypes.DWORD),
        ("scanCode", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


LRESULT = wintypes.LPARAM
HOOKPROC = ctypes.WINFUNCTYPE(
    LRESULT, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM
)


def _configure_user32(user32: ctypes.WinDLL) -> None:
    """宣告 64 位元 Windows API 參數與回傳型別，避免指標溢位。"""
    user32.SetWindowsHookExW.argtypes = [
        ctypes.c_int,
        HOOKPROC,
        wintypes.HINSTANCE,
        wintypes.DWORD,
    ]
    user32.SetWindowsHookExW.restype = wintypes.HHOOK

    user32.CallNextHookEx.argtypes = [
        wintypes.HHOOK,
        ctypes.c_int,
        wintypes.WPARAM,
        wintypes.LPARAM,
    ]
    user32.CallNextHookEx.restype = LRESULT

    user32.UnhookWindowsHookEx.argtypes = [wintypes.HHOOK]
    user32.UnhookWindowsHookEx.restype = wintypes.BOOL

    user32.PeekMessageW.argtypes = [
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    ]
    user32.PeekMessageW.restype = wintypes.BOOL

    user32.TranslateMessage.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.TranslateMessage.restype = wintypes.BOOL

    user32.DispatchMessageW.argtypes = [ctypes.POINTER(wintypes.MSG)]
    user32.DispatchMessageW.restype = LRESULT

    user32.MsgWaitForMultipleObjects.argtypes = [
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.BOOL,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    user32.MsgWaitForMultipleObjects.restype = wintypes.DWORD


class KeyboardCollector:
    """透過 Windows WH_KEYBOARD_LL 擷取底層按鍵時序。"""

    def __init__(self, on_event: Callable[[KeyEvent], bool | None]) -> None:
        """
        :param on_event: 事件回呼函式；若回傳 True 代表攔截（阻斷）該次按鍵事件傳遞。
        """
        self._on_event = on_event
        self._hook_id: int | None = None
        self._hook_proc_ref: HOOKPROC | None = None
        self._stop_requested: bool = False

    def start(self) -> None:
        """註冊全域低階鍵盤 Hook 並進入 Windows 訊息迴圈（僅限 Windows）。"""
        user32 = ctypes.windll.user32
        _configure_user32(user32)
        self._stop_requested = False

        def _low_level_handler(
            n_code: int, w_param: int, l_param: int
        ) -> int:
            try:
                if n_code >= 0 and w_param in (
                    WM_KEYDOWN,
                    WM_KEYUP,
                    WM_SYSKEYDOWN,
                    WM_SYSKEYUP,
                ):
                    kb = ctypes.cast(l_param, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                    event_type = (
                        "down" if w_param in (WM_KEYDOWN, WM_SYSKEYDOWN) else "up"
                    )
                    event = KeyEvent(
                        vk_code=int(kb.vkCode),
                        scan_code=int(kb.scanCode),
                        event_type=event_type,
                        timestamp_ms=time.perf_counter() * 1000.0,
                        is_software_injected=bool(kb.flags & LLKHF_INJECTED),
                    )
                    should_block = bool(self._on_event(event))
                    if should_block:
                        return 1
            except KeyboardInterrupt:
                self._stop_requested = True
            return user32.CallNextHookEx(self._hook_id, n_code, w_param, l_param)

        self._hook_proc_ref = HOOKPROC(_low_level_handler)
        self._hook_id = user32.SetWindowsHookExW(
            WH_KEYBOARD_LL, self._hook_proc_ref, None, 0
        )
        if not self._hook_id:
            raise RuntimeError("無法註冊 WH_KEYBOARD_LL Keyboard Hook。")

        msg = wintypes.MSG()
        try:
            while not self._stop_requested:
                user32.MsgWaitForMultipleObjects(0, None, False, 50, QS_ALLINPUT)
                while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                    if msg.message == 0x0012:  # WM_QUIT
                        self._stop_requested = True
                        break
                    user32.TranslateMessage(ctypes.byref(msg))
                    user32.DispatchMessageW(ctypes.byref(msg))
        finally:
            self.stop()

    def stop(self) -> None:
        """解除鍵盤 Hook。"""
        self._stop_requested = True
        if self._hook_id:
            ctypes.windll.user32.UnhookWindowsHookEx(self._hook_id)
            self._hook_id = None

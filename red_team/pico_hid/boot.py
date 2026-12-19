"""
Raspberry Pi Pico 2 W (CircuitPython 9.2+) — boot.py 範例
預設保持 CIRCUITPY 隨身碟與序列埠開啟，方便開發與修改腳本。
"""

import usb_hid

# 啟用標準 USB HID 鍵盤介面（Vendor ID: 0x2E8A）
usb_hid.enable((usb_hid.Device.KEYBOARD,))

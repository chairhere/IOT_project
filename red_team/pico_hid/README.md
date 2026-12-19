# Raspberry Pi Pico 2 W — HID 時序與 IME 測試端說明

本目錄存放用於 **Raspberry Pi Pico 2 W**（RP2350 + CYW43439）的 CircuitPython 鍵盤時序基準測試腳本，專門用於隔離實驗室中：
1. 產生不同速度／抖動（Jitter）參數的無害測試輸入，供 `blue_team` 蒐集微控制器 HID 時序資料集。
2. 觀察並驗證 Windows 10 **繁體中文輸入法（IME）** 對 USB HID 鍵碼的干擾與切換特徵。

---

## 1. Pico 2 W 韌體與函式庫準備

1. **下載專用 CircuitPython 韌體**：
   * Pico 2 W 採用 **RP2350** 與 **CYW43439**，必須下載 **Pico 2 W 專用版本（CircuitPython 9.2.0 以上）**，不可混用第一代 Pico / Pico W 或無無線版 Pico 2 的 `.uf2` 檔：
   * 官方下載頁面：https://circuitpython.org/board/raspberry_pi_pico2_w/
2. **刷入韌體**：
   * 按住 Pico 2 W 上的 **BOOTSEL** 鍵並插入電腦 USB，待出現 `RP2350` 磁碟機後，將 `.uf2` 拖曳放入即可自動重啟為 `CIRCUITPY` 磁碟機。
3. **安裝 `adafruit_hid` 函式庫**：
   * 下載對應 CircuitPython 9.x 版本的 Adafruit CircuitPython Bundle，將其中的 `lib/adafruit_hid/` 資料夾複製到 `CIRCUITPY/lib/adafruit_hid/`。
4. **部署測試腳本**：
   * 將本目錄的 `boot.py` 與 `code.py` 複製至 `CIRCUITPY` 根目錄。

---

## 2. 硬體安全開關（GP15 Safety Pin）

為避免將 Pico 2 W 插上開發主機時自動開始打字：
* **安全編輯模式（預設）**：`GP15` 腳位保持懸空（未接 `GND`），插入 USB 後板載 LED 慢閃 2 下即停止，不會送出任何鍵盤訊號。
* **實驗觸發模式**：以杜邦線將 `GP15`（Pin 20）與 `GND`（如 Pin 18）短接後插入目標測試 VM，LED 快閃提示 3 秒後，將於焦點視窗（如記事本）輸出無害測試字串 `MEDICAL_LAB_HID_TIMING_TEST_2026 [pico2w-check]`。

---

## 3. VirtualBox USB Passthrough 設定

* 於 VirtualBox 的 Windows 10 虛擬機設定 → **USB** → 新增 USB 篩選器：
  * **Vendor ID (VID)**：`2E8A`（Raspberry Pi）
* 確認測試全程僅於隔離網路 `Medical_Lab_Net` 內執行。

# Raspberry Pi Pico 2 W — HID 時序與 IME 測試端說明

本目錄存放用於 **Raspberry Pi Pico 2 W**（RP2350 + CYW43439）的 CircuitPython 鍵盤時序基準測試腳本，專門用於隔離實驗室中：
1. 產生不同速度／抖動（Jitter）參數的測試輸入，供 `blue_team` 蒐集微控制器 HID 時序資料集。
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
* **實驗觸發模式**：以杜邦線將 `GP15`（Pin 20）與 `GND`（如 Pin 18）短接後插入目標測試 VM，LED 快閃提示後依 `TEST_MODE` 執行對應測試。

---

## 3. VirtualBox USB Passthrough 設定

* 於 VirtualBox 的 Windows 10 虛擬機設定 → **USB** → 新增 USB 篩選器：
  * **Vendor ID (VID)**：`2E8A`（Raspberry Pi；刷入 CircuitPython 運作時若裝置管理員顯示 `239A` 則改填實際 VID）
* 確認測試全程僅於隔離網路 `Medical_Lab_Net` 內執行。

---

## 4. 情境 B：Wi-Fi 延遲遠端觸發測試（`TEST_MODE = "wifi_trigger"`）

利用 Pico 2 W 內建的 CYW43439 Wi-Fi 晶片模擬「先潛伏插入、待攻擊者離場後才遠端觸發」的威脅模型，藉此驗證防禦系統的持續監控能力。預設採用 **STA 模式（`WIFI_MODE = "sta"`）**，與一般物聯網連網架構一致、連線最穩定：

1. **設定 Wi-Fi 帳密（建議放 `CIRCUITPY/settings.toml`，勿提交至 Git）**：
   在 `CIRCUITPY` 根目錄建立 `settings.toml`，可一次存多組熱點（最多支援 `WIFI_SSID_1`～`WIFI_SSID_3`，開機時會依序自動嘗試，**哪一個有開就會連上哪一個**）：
   ```toml
   # 第 1 組：筆電 2.4GHz 行動熱點（優先）
   WIFI_SSID_1 = "LAPTOP-你的熱點名稱"
   WIFI_PASS_1 = "筆電熱點密碼"

   # 第 2 組：手機 2.4GHz 熱點（備援）
   WIFI_SSID_2 = "你的手機熱點名稱"
   WIFI_PASS_2 = "手機熱點密碼"
   ```
   * **小技巧**：改用自訂鍵名 `WIFI_SSID_1` / `WIFI_PASS_1` 可避免與 CircuitPython 系統保留字 `CIRCUITPY_WIFI_SSID` 的開機自動連線衝突（程式仍保留向下相容）。
   * **重要提醒**：Pico 2 W 僅支援 **2.4GHz** Wi-Fi；若使用 **iPhone 個人熱點**，務必開啟「**最大相容性**」。
   * *(若想改回由 Pico 自開熱點，可將 `code.py` 中的 `WIFI_MODE` 設為 `"ap"`。)*
2. **啟動與連線觸發**：
   * 確認 `code.py` 中 `TEST_MODE = "wifi_trigger"`。
   * 將 `GP15` 與 `GND` 短接後插入 Win10 VM（未接 `GND` 時仍保持安全編輯模式，不會開 Wi-Fi）。
   * 連線成功後板載 LED 會規律慢閃代表待命中。
   * 用同一區域網路下的手機或筆電瀏覽器開啟 **`http://pico2w.local/`**（或從序列埠輸出的 **`http://<IP>/`**），點選以下 3 個固定 `POST` 按鈕之一即可觸發（內建 3 秒冷卻與防連點保護，不開放任意指令輸入）：
     1. 時序基準字串（Notepad）
     2. CMD 診斷測試（`echo` / `whoami`）
     3. 情境 A 警示彈窗（Fileless Demo，需搭配 Kali 伺服器）
3. **建議展示對照**：
   * **雙層全開（`python -m blue_team.main --mode monitor --auto-lock`）**：插入 0.5 秒內 Layer 1 即偵測並收緊視窗至 6 鍵；一旦觸發或命中黑名單即攔截鎖屏。
   * **模擬 VID/PID 偽裝（`python -m blue_team.main --mode monitor --auto-lock --disable-usb-monitor`）**：插上潛伏 30 秒都沒事，用手機觸發後 Layer 2 仍會在半秒內靠按鍵行為特徵攔截！

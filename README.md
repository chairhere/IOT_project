# 智慧醫療終端資安防護專題 (Medical Terminal HID & Fileless Defense)

本專案針對智慧醫療終端面臨的 **BadUSB / USB HID 鍵盤注入（以 Raspberry Pi Pico 2 W 模擬）** 與後續異常指令執行威脅，設計一套結合 **按鍵行為特徵（Keystroke Dynamics）** 與 **即時異常阻斷／系統鎖定** 的輕量級防禦系統。

> 團隊與 AI 協作開發規範請參閱 [AGENTS.md](./AGENTS.md)。

---

## 硬體與環境需求

| 角色 | 設備 / 平台 | 規格與版本需求 |
| :--- | :--- | :--- |
| **HID 硬體端** | **Raspberry Pi Pico 2 W** | RP2350 + CYW43439 晶片、原生 VID `2E8A`（CircuitPython 運作時為 `239A`）、建議刷入穩定版 **CircuitPython 9.2.9** 與對應 `adafruit_hid` 函式庫 |
| **防禦終端 (Target)** | Windows 10 VM (VirtualBox) | Python 3.10+、啟用 USB Passthrough（填入板子實際顯示之 VID）、繁體中文輸入環境 |
| **測試分析端 (Lab)** | Kali Linux VM (VirtualBox) | 與 Windows 10 VM 同處隔離內部網路 `Medical_Lab_Net`（無 Default Gateway） |

---

## 專案結構

* [`AGENTS.md`](./AGENTS.md)：專題架構規範、硬體注意事項與安全實驗守則
* [`blue_team/`](./blue_team/)：Windows 防禦端核心程式（純 Python 標準庫可獨立執行）
  * `collector/`：Windows `WH_KEYBOARD_LL` 低階鍵盤 Hook、資料錄製（`recorder.py`）與 USB HID 白名單／黑名單監控（`usb_whitelist.py`）
  * `detector/`：Dwell Time（按壓停留時間）與 Flight Time（按鍵間隔時間）特徵計算、異常判定、`extract_features.py` 彙整與 `plot_features.py` 圖表繪製
  * `guard/`：告警日誌、自動鎖定螢幕（`LockWorkStation`）、自動黑名單紀錄與輸入阻斷處置
* [`red_team/`](./red_team/)：隔離實驗室模擬測試端
  * `pico_hid/`：Raspberry Pi Pico 2 W (CircuitPython) 打字時序注入、情境 A/B 腳本與設定說明
  * `metasploit/`：隔離網路 (`Medical_Lab_Net`) 實驗操作說明與展示腳本 `lab_demo_server/benign_alert.ps1`
* [`data/`](./data/)：真人打字與 Pico 2 W HID 注入之時序資料集規範（原始檔預設不進 Git）
* [`docs/`](./docs/)：實驗網路拓撲、專題結案報告與視覺化圖表
  * [`docs/final_report.md`](./docs/final_report.md)：完整專題結案報告（架構、實驗數據、排錯紀錄與口試 Q&A）
  * [`docs/charts/index.html`](./docs/charts/index.html)：Keystroke Dynamics 特徵視覺化圖表預覽頁（PNG / SVG）

---

## 快速開始（防禦端開發環境）

1. **建立虛擬環境並安裝選用套件**（目前 `blue_team` 僅使用 Python 標準庫，也可先跳過直接執行）：
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **執行防禦端離線自我測試**：
   ```powershell
   python -m blue_team.main --mode dry-run
   ```
3. **準備 Pico 2 W**：
   參閱 [`red_team/pico_hid/README.md`](./red_team/pico_hid/README.md) 完成 CircuitPython 9.2.9 韌體燒錄、`adafruit_hid` 與 `settings.toml` 部署。

---

## 常用指令速查（Command Cheat Sheet）

### 1. 防禦端啟動與 USB 白名單管理（Windows 10 VM / 本機）

> 所有指令請在專案根目錄（`IOT_project` 或 VM 內的 `Desktop\IOT`）下執行。

| 用途 | 指令 |
| :--- | :--- |
| **離線自我測試** | `python -m blue_team.main --mode dry-run` |
| **一鍵建立／重置白名單**（先拔掉 Pico 2 W） | `python -m blue_team.main --mode init-whitelist` |
| **查詢目前連線 HID 裝置 `VID/PID`** | `python -c "from blue_team.collector import enumerate_present_hid_devices; print([d.vid_pid for d in enumerate_present_hid_devices()])"` |
| **啟動監控（純告警與攔截，不鎖屏）** | `python -m blue_team.main --mode monitor` |
| **雙層完整防禦＋自動鎖屏＋黑名單二次秒鎖** | `python -m blue_team.main --mode monitor --auto-lock` |
| **嚴格白名單（未授權 USB 一插入即鎖屏）** | `python -m blue_team.main --mode monitor --auto-lock --strict-usb-lock` |
| **僅開 Layer 2（模擬 VID/PID 偽裝對照）** | `python -m blue_team.main --mode monitor --auto-lock --disable-usb-monitor` |

* **手動修改白／黑名單**：編輯 `blue_team/config/usb_whitelist.json`（Demo 重置黑名單時，將 `blacklisted_vid_pids` 改回 `[]` 存檔，或重跑 `--mode init-whitelist`）。

### 2. 按鍵時序資料採集（`--mode record`）

* 只記錄 `data/raw/*.csv`、不偵測也不攔截；加上 `--start-paused` 後，就定位按 **`F9`** 開始／暫停，完成後按 **`Ctrl + C`** 結束並顯示統計摘要。
* 建議加上 **`--anonymize-keys`** 去識別化鍵碼（僅留時序）；組員可於 `--label` 後加 `_u1` / `_u2` / `_u3` 區分。

```powershell
# 真人一般打字（固定公開測試文本）
python -m blue_team.main --mode record --label human_normal --start-paused --anonymize-keys

# 高速輸入 / osu! 壓力測試
python -m blue_team.main --mode record --label human_fast --start-paused --anonymize-keys

# Pico 2 W 注入測試（不建議去識別化，以利計算 unique_key_ratio）
python -m blue_team.main --mode record --label pico2w_fast --start-paused
```

### 3. 特徵彙整與視覺化圖表

```powershell
# 彙整 data/raw/*.csv 並輸出統計表與 data/processed/features.csv
python -m blue_team.detector.extract_features

# 自訂滑動視窗參數（選用）
python -m blue_team.detector.extract_features --input-dir data\raw --output data\processed\features.csv --window-size 12 --step 6

# 依 features.csv 產生 SVG 圖表與 docs/charts/index.html 預覽頁
python -m blue_team.detector.plot_features
```

### 4. 情境 A：隔離網路 (`Medical_Lab_Net`) 與 Kali Linux VM

1. **Kali Linux VM 設定靜態 IP（`192.168.56.20/24`）**：
   ```bash
   # 先確認網卡名稱（通常為 eth0）
   ip a

   sudo ip addr flush dev eth0
   sudo ip addr add 192.168.56.20/24 dev eth0
   sudo ip link set eth0 up
   ```
2. **Kali Linux VM 啟動展示腳本伺服器**（於存放 `benign_alert.ps1` 的目錄執行）：
   ```bash
   python3 -m http.server 8000 --bind 192.168.56.20
   ```
3. **Windows 10 VM 驗證隔離與連通性**（Win10 靜態 IP 設為 `192.168.56.10/24`，**預設閘道留白**）：
   ```powershell
   ping 192.168.56.20   # 應可通
   ping 8.8.8.8         # 應失敗（確認完全隔離）
   ```

### 5. 情境 B：Pico 2 W Wi-Fi 設定與 Thonny 除錯

* **`CIRCUITPY/settings.toml` 多組熱點寫法**（可存 1～3 組 2.4GHz 熱點，開機先掃描再自動連線）：
  ```toml
  WIFI_SSID_1 = "筆電2.4GHz熱點名稱"
  WIFI_PASS_1 = "筆電熱點密碼"

  WIFI_SSID_2 = "手機2.4GHz熱點名稱"
  WIFI_PASS_2 = "手機熱點密碼"
  ```
* **瀏覽器控制頁網址**：`http://pico2w.local/`（若無法解析，改開 Thonny 印出的 `http://<IP>/`；若 Port 80 被佔用會自動改用 `:8080`）。
* **安全停止與重開機**（開發時請避開 `Ctrl + D` 軟重啟，改用 Thonny 的 Run 按鈕）：
  * 停止伺服器：在 Thonny 按 **`Ctrl + C`**，或直接拔掉 **`GP15`** 杜邦線（0.5 秒內自動安全關閉）。
  * 免拔 USB 硬重開機（於 Thonny `>>>` 執行）：
    ```python
    import microcontroller; microcontroller.reset()
    ```


---

## 注意事項

1. pico 2w原版本 :
   ```
   (name='micropython', version=(1, 28, 0, ''), _machine='Raspberry Pi Pico 2 W with RP2350', _mpy=7942, _build='RPI_PICO2_W', _thread='unsafe') 3.4.0; MicroPython v1.28.0 on 2026-04-06
   ```

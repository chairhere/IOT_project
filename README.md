# 智慧醫療終端資安防護專題 (Medical Terminal HID & Fileless Defense)

本專案針對智慧醫療終端面臨的 **BadUSB / USB HID 鍵盤注入（以 Raspberry Pi Pico 2 W 模擬）** 與後續異常指令執行威脅，設計一套結合 **按鍵行為特徵（Keystroke Dynamics）** 與 **即時異常阻斷／系統鎖定** 的輕量級防禦系統。

> 團隊與 AI 協作開發規範請參閱 [AGENTS.md](./AGENTS.md)。

---

## 硬體與環境需求

| 角色 | 設備 / 平台 | 規格與版本需求 |
| :--- | :--- | :--- |
| **HID 硬體端** | **Raspberry Pi Pico 2 W** | RP2350 晶片、USB VID `2E8A`、刷入 **CircuitPython 9.2+** (`raspberry_pi_pico2_w` 韌體) 與 `adafruit_hid` 函式庫 |
| **防禦終端 (Target)** | Windows 10 VM (VirtualBox) | Python 3.10+、啟用 USB Passthrough (`2E8A`)、繁體中文輸入環境 |
| **測試分析端 (Lab)** | Kali Linux VM (VirtualBox) | 與 Windows 10 VM 同處隔離內部網路 `Medical_Lab_Net` |

---

## 專案結構

* [`AGENTS.md`](./AGENTS.md)：專題架構規範、硬體注意事項與安全實驗守則
* [`blue_team/`](./blue_team/)：Windows 防禦端核心程式
  * `collector/`：Windows Low-Level Keyboard Hook 按鍵時序擷取
  * `detector/`：Dwell Time（按壓停留時間）與 Flight Time（按鍵間隔時間）特徵計算與異常判定
  * `guard/`：告警日誌、自動鎖定螢幕（`LockWorkStation`）與輸入阻斷處置
* [`red_team/`](./red_team/)：隔離實驗室模擬測試端
  * `pico_hid/`：Raspberry Pi Pico 2 W (CircuitPython) 無害打字時序注入測試腳本與繁中 IME 測試說明
  * `metasploit/`：隔離網路 (`Medical_Lab_Net`) 實驗紀錄範本與觀察指標
* [`data/`](./data/)：真人打字與 Pico 2 W HID 注入之時序資料集規範（原始檔預設不進 Git）
* [`docs/`](./docs/)：實驗網路拓撲、攻擊鏈分析與防禦評估文件

---

## 快速開始（防禦端開發環境）

1. **建立虛擬環境並安裝套件**（於 Windows 10 測試機）：
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **執行防禦端骨架測試**：
   ```powershell
   python -m blue_team.main --mode dry-run
   ```
3. **準備 Pico 2 W**：
   參閱 [`red_team/pico_hid/README.md`](./red_team/pico_hid/README.md) 完成 CircuitPython 9.2+ 韌體燒錄與 `adafruit_hid` 部署。


---

## 注意事項

1. pico 2w原版本 :
   ```
   (name='micropython', version=(1, 28, 0, ''), _machine='Raspberry Pi Pico 2 W with RP2350', _mpy=7942, _build='RPI_PICO2_W', _thread='unsafe') 3.4.0; MicroPython v1.28.0 on 2026-04-06
   ```

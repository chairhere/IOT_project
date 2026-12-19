# 智慧醫療終端資安防護專題：AGENTS.md

## 1. 專題核心目標
本專題旨在於隔離的實驗環境中，研究並防禦**「智慧醫療終端透過 USB HID (Raspberry Pi Pico 2 W) 結合無檔案記憶體載入 (Fileless Payload)」**的攻擊鏈路，並實作一套結合**按鍵行為特徵（Keystroke Dynamics）**與**即時介面控管／異常輸入阻斷**的多層次防禦系統。

---

## 2. 實驗環境與技術棧（已定案）

* **虛擬化平台**：VirtualBox（所有攻防測試限定於隔離內部網路 `Medical_Lab_Net`，**嚴禁外連真實醫療網路或公網設備**）。
* **防禦端（模擬智慧醫療終端）**：Windows 10 虛擬機
  * 透過 VirtualBox USB Passthrough 掛載 **Raspberry Pi Pico 2 W**（Vendor ID: `2E8A`）。
  * 防禦技術方向：USB VID/PID 裝置識別與白名單概念、按鍵行為特徵偵測（Windows Low-Level Keyboard Hook `WH_KEYBOARD_LL`）、AMSI、程序／網路行為監控與異常自動鎖定（`LockWorkStation`）。
* **攻擊模擬端（實體硬體）**：**Raspberry Pi Pico 2 W**（RP2350 + CYW43439）
  * 韌體與語言：**CircuitPython 9.2+**（需使用 `raspberry_pi_pico2_w` 專用 `.uf2` 韌體，搭配 `adafruit_hid` 函式庫）。
  * 硬體注意事項：
    * 板載 LED（`board.LED`）由 CYW43439 無線晶片控制。
    * 若實驗僅聚焦於純 USB HID 攻擊鏈路，建議於腳本中保持 Wi-Fi／BLE 關閉以單純化實驗變因。
  * 輸入法注意事項：需考量目標機 **繁體中文輸入法（IME）干擾**（例如注音／倉頡英數模式誤觸、符號映射偏移），實作時可評估強制英數切換、剪貼簿／Alt-Code ASCII 注入比較，以及這些繞過手法在 Keystroke Dynamics 上的時序特徵差異。
* **實驗網路與後滲透分析平台**：Kali Linux 虛擬機
  * 工具：**Metasploit Framework**（僅限隔離實驗室 `Medical_Lab_Net` 內進行連線驗證與防禦告警觸發測試）。
  * 網路拓撲：與 Windows 10 虛擬機位於同一 VirtualBox 內部網路（`Medical_Lab_Net`）。

---

## 3. 專案目錄結構

```text
IOT_project/
├── AGENTS.md                 # AI 代理與團隊協作規範
├── README.md                 # 專案總覽、快速啟動與硬體準備說明
├── requirements.txt          # 防禦端與資料分析 Python 套件清單
├── red_team/                 # 攻擊端模擬與時序基準測試（Red Teaming / HID Benchmark）
│   ├── pico_hid/             # Pico 2 W CircuitPython 測試腳本（code.py, boot.py, README.md）
│   └── metasploit/           # 隔離實驗室驗證紀錄範本與網路設定筆記（不含實戰惡意載荷）
├── blue_team/                # 防禦端實作（Blue Teaming）
│   ├── main.py               # 防禦系統主程式入口
│   ├── collector/            # Windows Keyboard Hook 事件擷取模組
│   ├── detector/             # Dwell/Flight Time 特徵計算與異常偵測模組
│   └── guard/                # 自動鎖定、告警觸發與日誌記錄模組
├── data/                     # 鍵盤時序資料集（真人 vs. Pico 2 W 注入，切勿提交敏感個資）
│   ├── raw/                  # 原始按鍵事件紀錄 (.csv / .jsonl)
│   └── processed/            # 特徵提取後資料集
└── docs/                     # 實驗拓撲圖、攻擊鏈分析、測試紀錄與報告
```

---

## 4. 開發與安全協作守則

1. **安全邊界**：所有 HID 注入測試腳本預設僅輸出無害測試字串（用於蒐集時序特徵與驗證 IME 行為），切勿在版本庫中提交可對外連線或具破壞性之惡意 Payload。
2. **資料隱私**：`data/raw/` 採集真人打字樣本時，僅限使用固定公開測試文本，**嚴禁在醫療系統或日常背景模式下側錄密碼與個人敏感資訊**。
3. **模組解耦**：`blue_team` 保持 `collector`（事件擷取）→ `detector`（特徵與判定）→ `guard`（處置與紀錄）三層分離，方便後續替換統計規則或機器學習模型。

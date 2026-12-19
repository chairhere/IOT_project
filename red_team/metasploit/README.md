# 隔離實驗室連線與告警驗證筆記範本 (`Medical_Lab_Net`)

> **安全聲明**：本目錄僅用於記錄隔離內部網路（VirtualBox Internal Network: `Medical_Lab_Net`）之實驗拓撲參數、Windows Defender / AMSI / 程序監控觸發觀察紀錄，**切勿將任何可執行惡意載荷（Payload 二進位檔或實戰攻擊腳本）提交至版本控制庫**。

## 1. 隔離網路規劃建議

| 節點角色 | 作業系統 | VirtualBox 網路模式 | 內部網路名稱 | 建議實驗 IP |
| :--- | :--- | :--- | :--- | :--- |
| 模擬醫療終端 (Blue Team) | Windows 10 VM | Internal Network | `Medical_Lab_Net` | `192.168.56.10` |
| 實驗對照端 (Lab Listener) | Kali Linux VM | Internal Network | `Medical_Lab_Net` | `192.168.56.20` |

* 啟動實驗前請於兩台 VM 確認**無 Default Gateway 通往外網**（`ping 8.8.8.8` 應失敗），確保完全隔離。

## 2. 防禦驗證觀察清單

在後續整合測試階段，建議依序記錄各防禦層的攔截時間點：
1. **Layer 1 — USB 裝置層**：Pico 2 W (`VID_2E8A`) 掛載事件與複合裝置（HID + Mass Storage / CDC）識別時間。
2. **Layer 2 — 按鍵行為特徵層（核心實作）**：`blue_team` 在第幾個按鍵事件內完成異常判定並觸發 `LockWorkStation` 或攔截輸入。
3. **Layer 3 — 系統內建防護與程序監控對照**：Windows Event Log（PowerShell Script Block Logging Event ID `4104`、AMSI 攔截紀錄）與異常子程序衍生偵測。

## 3. 情境 A：無害 Fileless 記憶體載入視覺化 Demo 操作步驟

> 僅限於隔離內部網路 `Medical_Lab_Net` 內執行。目標腳本 [`lab_demo_server/benign_alert.ps1`](./lab_demo_server/benign_alert.ps1) 完全唯讀，僅彈出警示視窗。

### Step 1：確認兩台 VM 的隔離靜態 IP
* **Kali Linux VM**（Internal Network: `Medical_Lab_Net`）：設為 `192.168.56.20/24`（不設 Default Gateway）。
* **Windows 10 VM**（Internal Network: `Medical_Lab_Net`）：設為 `192.168.56.10/24`（不設 Default Gateway）。
* 驗證隔離與連通性：在 Win10 VM 中確認 `ping 192.168.56.20` 可通、`ping 8.8.8.8` 失敗。

### Step 2：於 Kali Linux VM 啟動無害展示腳本伺服器
將 `red_team/metasploit/lab_demo_server/` 目錄（含 `benign_alert.ps1`）複製至 Kali Linux VM，執行：
```bash
cd lab_demo_server
python3 -m http.server 8000 --bind 192.168.56.20
```

### Step 3：準備 Pico 2 W
1. 在 `GP15` 懸空（安全模式）下插上電腦，編輯 `CIRCUITPY/code.py`：
   * 將 `TEST_MODE` 設為 `"fileless_benign"`。
   * 確認 `KALI_LAB_URL = "http://192.168.56.20:8000/benign_alert.ps1"`。

### Step 4：前後對照展示（強烈視覺對比）
1. **建立 USB HID 白名單（Win10 VM，確認 Pico 2 W 未插入）**：
   ```powershell
   python -m blue_team.main --mode init-whitelist
   ```
2. **對照組（未啟用防禦）**：
   * 關閉 `blue_team` 監控。
   * 將 Pico 2 W 的 `GP15` 接 `GND` 插入（透過 VirtualBox `VID: 2E8A` Passthrough 交給 Win10 VM）。
   * **預期結果**：約 2～3 秒內自動開啟 PowerShell 並從 Kali 載入 `benign_alert.ps1` 至記憶體執行，Win10 螢幕彈出警示視窗，Kali 終端機出現 `GET /benign_alert.ps1 200`。
3. **實驗組（啟用 Layer 1 USB 白名單 + Layer 2 按鍵行為雙層防禦）**：
   * 在 Win10 VM 執行：
     ```powershell
     python -m blue_team.main --mode monitor --auto-lock
     ```
     （若希望未授權 USB HID 一插入就立即鎖屏，可再加 `--strict-usb-lock`。）
   * 再次將 `GP15` 接 `GND` 插入 Pico 2 W。
   * **預期結果**：Layer 1 偵測到 `VID_2E8A` 並將 Layer 2 視窗收緊至 **6 鍵**；指令剛打到一半即觸發異常攔截並執行 `LockWorkStation()`，Kali 端完全收不到任何請求！

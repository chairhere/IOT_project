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

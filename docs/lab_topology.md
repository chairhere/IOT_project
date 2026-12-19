# 智慧醫療終端資安防護專題：實驗拓撲與防禦架構

## 1. 隔離實驗環境拓撲 (`Medical_Lab_Net`)

```mermaid
flowchart LR
    subgraph Physical["實體硬體"]
        PICO["Raspberry Pi Pico 2 W<br/>(RP2350 / VID: 2E8A / CircuitPython 9.2+)"]
    end

    subgraph VBox["VirtualBox 隔離內部網路 (Medical_Lab_Net)"]
        WIN10["Windows 10 VM<br/>模擬智慧醫療終端 (Blue Team)"]
        KALI["Kali Linux VM<br/>實驗對照與封包觀察端"]
    end

    PICO -- "USB Passthrough (HID Keyboard)" --> WIN10
    WIN10 <-->|"僅限內部網路 192.168.56.0/24<br/>無外網閘道"| KALI
```

## 2. 防禦端三層處理流程 (`blue_team`)

```mermaid
flowchart TD
    HID["USB HID 鍵盤輸入事件"] --> HOOK["Collector: WH_KEYBOARD_LL 低階鍵盤 Hook"]
    HOOK --> FEAT["Detector: 滑動視窗計算 Dwell Time & Flight Time"]
    FEAT --> JUDGE{"是否呈現超高速或<br/>極低變異數注入特徵？"}
    JUDGE -- "否 (正常醫護人員輸入)" --> PASS["放行按鍵事件至醫療應用程式"]
    JUDGE -- "是 (疑似 Pico 2 W / BadUSB)" --> GUARD["Guard: 攔截後續按鍵 + 寫入告警日誌 + LockWorkStation()"]
```

## 3. Pico 2 W 硬體特性與研究重點

1. **硬體平台差異（Pico 2 W vs. 初代 Pico）**：
   * 採用新一代 **RP2350** 雙核心微控制器與 **CYW43439** 無線晶片，效能更高且時鐘穩定，未加隨機抖動時之 HID keystroke 間隔標準差極低。
   * 雖具備 2.4GHz Wi-Fi / BLE 能力，本階段專題實驗請先聚焦於 **純 USB HID 鍵盤注入與防禦**；後續延伸討論可評估「無線遠端觸發 BadUSB（類 O.MG Cable / Wi-Fi Rubber Ducky 威脅模型）」時，主機端透過按鍵行為特徵防禦的通用性優勢（即使攻擊者延後觸發時機以繞過插入瞬間偵測，開始注入按鍵時仍會被 Keystroke Dynamics 攔截）。
2. **繁體中文輸入法（IME）干擾分析**：
   * 台灣醫療院所終端常預設開啟微軟注音或第三方中文輸入法，直接發送英數鍵碼易變成注音符號拼字。
   * 後續實驗將紀錄不同切換／繞過方式（如 `Shift`、`Ctrl+Space`、Alt-Code 數字鍵盤碼、剪貼簿貼上）所產生的特殊按鍵組合與時序特徵，作為偵測器的輔助規則。

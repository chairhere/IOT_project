# 鍵盤時序資料集規範 (`data/`)

本目錄用於存放「真人打字」與「Raspberry Pi Pico 2 W HID 注入」之按鍵時序樣本，供特徵統計與模型評估使用。

## 隱私與合規注意事項
* **禁止背景側錄**：採集真人樣本時，僅可在受測者知情且於專用採集視窗輸入**固定公開測試短文**時錄製，嚴禁於日常使用或包含帳號密碼之情境下執行錄製。
* `.gitignore` 已預設忽略 `data/raw/*.csv`、`data/raw/*.jsonl` 與 `data/processed/*.csv`，避免誤將原始打字紀錄推送至遠端儲存庫。

## 建議欄位格式 (`data/raw/`)

| 欄位名稱 | 型別 | 說明 |
| :--- | :--- | :--- |
| `session_id` | `string` | 單次採集批次識別碼 |
| `source_label` | `string` | `human` 或 `pico2w_fast` / `pico2w_jitter` |
| `vk_code` | `int` | Windows Virtual-Key Code（研究時序時亦可去識別化僅保留按鍵類別） |
| `scan_code` | `int` | 硬體掃描碼 |
| `event_type` | `string` | `down` 或 `up` |
| `timestamp_ms` | `float` | 高精度單調時鐘毫秒時間戳（`time.perf_counter() * 1000`） |
| `is_software_injected` | `bool` | `LLKHF_INJECTED` 旗標（區分軟體 API 注入與實體 USB HID 硬體注入） |

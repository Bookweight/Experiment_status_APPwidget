# Experiment Status Widget

![Python](https://img.shields.io/badge/Python-3.8%2B-blue?style=flat-square&logo=python)
![Dependencies](https://img.shields.io/badge/Dependencies-stdlib%20only-success?style=flat-square)
![GitHub Gist](https://img.shields.io/badge/Transport-GitHub%20Gist-181717?style=flat-square&logo=github)
![ntfy](https://img.shields.io/badge/Notify-ntfy-317f6f?style=flat-square)

> **[開啟即時實驗狀態](https://bookweight.github.io/Experiment_status_APPwidget/)**
> 頁面開著時每 2 分鐘自動更新。實驗進度有變就會推送，GPU 數字最多落後約 15 分鐘。第一次開啟時貼上 gist ID，之後會記在該裝置上。

<div style="background: #e5e7eb; border-radius: 9999px; padding: 2px; width: fit-content; min-width: 180px; position: relative; display: flex; align-items: center;">
  <!-- Glider Background (Absolute - Right Aligned) -->
  <div style="position: absolute; right: 2px; top: 2px; bottom: 2px; width: calc(50% - 2px); background: #10b981; border-radius: 9999px; z-index: 1;"></div>

  <!-- Inactive Link (English) -->
  <a href="README.md" style="flex: 1; position: relative; z-index: 2; text-align: center; text-decoration: none; padding: 6px 16px; display: block;">
    <span style="color: #4b5563; font-weight: 500; font-family: system-ui, -apple-system, sans-serif; font-size: 14px;">English</span>
  </a>

  <!-- Active Text (Chinese) -->
  <div style="flex: 1; position: relative; z-index: 2; text-align: center; padding: 6px 16px;">
    <span style="color: white; font-weight: 600; font-family: system-ui, -apple-system, sans-serif; font-size: 14px; display: block;">繁體中文</span>
  </div>
</div>

把訓練 server 上的實驗與 GPU 狀態顯示在手機桌面 widget，並在 GPU 空閒時推送通知。server 上由 cron 把一份小 JSON 推到 GitHub secret Gist，手機 widget 再去讀它；server 不需要開放任何對外連線。

## 功能特色

*   **不用逐一設定實驗**：直接讀 `expstat` daemon 寫的狀態檔，新實驗與新佇列會自動出現。
*   **widget 直接可用的欄位**：`summary`、`gpu`、`e1`、`e2` 都是排好版的短字串（每張 GPU 一行），widget 只要顯示即可。
*   **異常提示**：工作的 log 超過 30 分鐘沒動就標成「可能卡住」；`expstat` daemon 停止更新時也會亮警示。
*   **不洗版的推送**：內容有變才推送，另外至少每 15 分鐘推一次心跳，讓 widget 知道 server 還活著。
*   **GPU 空閒通知（可選）**：所有 GPU 連續空閒 10 分鐘時，以 [ntfy](https://ntfy.sh) 推送通知；每小時最多 1 則、每天最多 3 則。
*   **本地時間**：server 是 UTC，但所有顯示時間一律為 UTC+8。
*   **零依賴**：只用 Python 標準函式庫。

## 架構

```text
 Server                                                    手機
┌──────────────────────────────────────────────┐
│ expstat daemon ──► status/state.json         │
│                         │（每分鐘讀一次）    │
│ cron ──► expstatus.py ──┤                    │
│                         ├─ PATCH ──► secret Gist status.json ──► 桌面 widget
│                         └─ POST ───► ntfy.sh/<topic> ─────────► ntfy App 通知
└──────────────────────────────────────────────┘
```

1.  `expstat` daemon（另一個 GPU 工作監控程式，不在本 repo）約每分鐘寫一次 `status/state.json`：GPU、正在跑的工作、進度、預估完成時間、佇列步驟。
2.  cron 每分鐘執行 `expstatus.py`，把它整理成簡短的 JSON；路徑與 PID 都會拿掉，本機資訊不會離開 server。
3.  程式對內容算雜湊（不含時間戳與一直在變的 GPU 數字）；雜湊改變或已過 15 分鐘才推到 Gist。
4.  `secrets.json` 裡有 `ntfy_topic` 時，順便檢查 GPU 是否空閒並發通知。
5.  推送紀錄與空閒通知計數存在 `~/.config/expstatus/state.json`。

## 專案結構

```text
.
├── expstatus.py      # 全部功能：產生狀態 JSON、推到 Gist、空閒通知
├── secrets.json      # gist_token 與 ntfy_topic（不進 git，chmod 600）
├── cron.log          # cron 執行之錯誤輸出；空的代表沒有錯誤（不進 git）
├── README.md         # 英文說明
└── README.zh-TW.md   # 繁體中文說明
```

## 輸出格式

Gist 中之 `status.json`：

```json
{
 "updated": "12-15 16:09",
 "summary": "2卡運行1實驗中",
 "alert": 0,
 "gpu": "GPU0 52% 22/45G · GPU1 41% 22/48G",
 "e1": "G0 exp12 eval val 93% 剩0:22（16:31）",
 "e2": "G1 exp12 eval test 93% 剩0:20（16:29）",
 "exps": [{"name": "exp12", "label": "eval val", "gpu": 0, "state": "running",
           "pct": 93, "eta": "12-15 16:31", "left": "0:22", "step": "8/14"}],
 "gpus": [{"i": 0, "util": 52, "mem": 22, "memt": 45}]
}
```

| 欄位 | 意義 |
|---|---|
| `updated` | 這次執行之時間（UTC+8，`MM-DD HH:MM`）；widget 可顯示它，判斷資料是否過期 |
| `summary` | `N卡運行M實驗中`；沒有工作時為 `GPU 閒置`；daemon 停止時為 `expstat 沒在更新`；有卡住之工作時後面加 `· K 需要看` |
| `alert` | 有需要注意之狀況（工作卡住或 daemon 停止）為 `1`，否則為 `0`；可用來改變 widget 顏色 |
| `gpu` | 所有 GPU 之使用率與顯存，一行（使用率為近 5 分鐘平均） |
| `e1`、`e2` | 每個正在跑之工作一行：GPU、實驗、目前步驟、進度、剩餘時間與完成時間 |
| `exps`、`gpus` | 同樣的資料之陣列版，給要自己排版之 widget 用 |

## 安裝與設定

<details>
<summary><strong>點擊展開詳細設定步驟</strong></summary>

1.  **前置需求**
    *   server 上有 Python 3.8+
    *   `expstat` daemon 在執行（它會寫 `status/state.json`；用環境變數 `EXPSTAT_STATE` 指定其位置，預設為 `~/expstat/status/state.json`）
    *   GitHub 帳號

2.  **建立 Gist**
    *   到 <https://gist.github.com> 建一個 **secret** Gist，內含一個檔案 `status.json`（內容寫 `{}` 即可）。
    *   把 ID（Gist 網址最後那串）填入 `expstatus.py` 中之 `GIST_ID`。

3.  **建立 token**
    *   GitHub → Settings → Developer settings → Personal access tokens。
    *   classic token：只勾 `gist`；fine-grained token：把 *Gists* 設為 *Read and write*。

4.  **寫 `secrets.json`**（與 `expstatus.py` 同目錄）：
    ```json
    {
        "gist_token": "ghp_...",
        "ntfy_topic": "一串很長的隨機-topic-名稱"
    }
    ```
    ```bash
    chmod 600 secrets.json   # 群組或其他人可讀時，程式會拒絕執行
    ```
    不要空閒通知就不要放 `ntfy_topic`。知道 topic 名稱的人都能讀取與發送該 topic 之訊息，所以請用夠長的隨機字串。

5.  **測試**
    ```bash
    python3 expstatus.py --dry-run   # 只印出 JSON，不推送
    python3 expstatus.py             # 推送一次，到 Gist 確認
    ```

6.  **用 cron 排程**（`crontab -e`）：
    ```cron
    EXPSTAT_STATE=/path/to/status/state.json
    * * * * * cd /path/to/exp_tracker && /usr/bin/python3 expstatus.py >> cron.log 2>&1
    ```

</details>

## 手機設定

<details>
<summary><strong>點擊展開手機設定步驟</strong></summary>

1.  **Widget**
    *   任何能從網址讀 JSON 之 widget App 都可以（例如 iPhone 之 Scriptable、Android 之 KWGT）。
    *   資料網址：`https://gist.githubusercontent.com/<user>/<GIST_ID>/raw/status.json`。網址中不帶 commit hash 時永遠拿到最新版本；GitHub 會快取幾分鐘，所以 widget 可能晚幾分鐘更新。
    *   顯示 `summary`、`gpu`、`e1`、`e2` 與 `updated`；`alert` 可用來顯示警示色。

2.  **ntfy 通知**
    *   安裝 **ntfy** App（Google Play／App Store，開發者 Philipp C. Heckel）。
    *   按 **＋**，輸入與 `secrets.json` 中 `ntfy_topic` 完全相同之值，伺服器保留預設之 `ntfy.sh`，按 **Subscribe**。
    *   ntfy.sh 會保留約 12 小時內之訊息，訂閱後應立即看到最近之訊息；看得到就代表 topic 正確。
    *   Android：允許通知、電池用量設為「不限制」，並在 topic 設定開啟 *Instant delivery*。iPhone：允許 ntfy 之通知。

</details>

## 參數設定

所有設定都是 `expstatus.py` 開頭之常數：

| 常數 | 預設 | 意義 |
|---|---|---|
| `STALL_MIN` | 30 | 執行中之工作 log 幾分鐘沒動就標為「可能卡住」 |
| `DAEMON_STALE_MIN` | 10 | `state.json` 幾分鐘沒更新就視為 daemon 已停止 |
| `FORCE_PUSH_MIN` | 15 | 內容沒變時之心跳推送間隔 |
| `IDLE_UTIL`／`IDLE_MEM_GB` | 10／2 | 使用率低於 10 % 且顯存低於 2 GB 才算空閒 |
| `IDLE_GPUS` | `[0, 1]` | 只拿這幾張 GPU 判斷是否空閒；其他卡不管 |
| `IDLE_MIN_GPUS` | `None` | `IDLE_GPUS` 中幾張空閒才通知；`None` 代表這幾張全部 |
| `IDLE_GRACE_MIN` | 10 | 連續空閒幾分鐘才通知（避免佇列換步驟之空檔誤報） |
| `IDLE_EVERY_MIN` | 60 | 兩則通知至少間隔幾分鐘 |
| `IDLE_MAX_PER_DAY` | 3 | 每天最多幾則（以 UTC+8 日期計） |

## 疑難排解

*   **widget 沒更新**：確認 `cron.log` 是空的，且 Gist 中之 `updated` 有在往前走。`cron.log` 出現 `gist 推送失敗` 通常是 token 過期或沒有 Gist 權限。
*   **摘要顯示 `expstat 沒在更新`**：`expstat` daemon 停了，請重新啟動。
*   **收不到 ntfy 通知**：在 App 中打開該 topic。訊息有列出來，代表是手機通知或電池設定的問題；沒有列出來，代表 topic 名稱不一致。
*   **手動送測試通知**：
    ```bash
    python3 -c "import expstatus as e; e.notify(e.read_secret('ntfy_topic'), 'GPU idle', 'test')"
    ```

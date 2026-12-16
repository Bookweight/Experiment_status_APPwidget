# Experiment Status Widget

![Python](https://img.shields.io/badge/Python-3.8%2B-blue?style=flat-square&logo=python)
![Dependencies](https://img.shields.io/badge/Dependencies-stdlib%20only-success?style=flat-square)
![GitHub Gist](https://img.shields.io/badge/Transport-GitHub%20Gist-181717?style=flat-square&logo=github)
![ntfy](https://img.shields.io/badge/Notify-ntfy-317f6f?style=flat-square)

> **[Open the live experiment status](https://bookweight.github.io/Experiment_status_APPwidget/)**
> Refreshes every 2 minutes while open. Job progress is pushed when it changes; GPU numbers can lag by up to 15 minutes. Paste the gist ID on first visit; the device remembers it.

<div style="background: #e5e7eb; border-radius: 9999px; padding: 2px; width: fit-content; min-width: 180px; position: relative; display: flex; align-items: center;">
  <!-- Glider Background (Absolute) -->
  <div style="position: absolute; left: 2px; top: 2px; bottom: 2px; width: calc(50% - 2px); background: #10b981; border-radius: 9999px; z-index: 1;"></div>

  <!-- Active Text (English) -->
  <div style="flex: 1; position: relative; z-index: 2; text-align: center; padding: 6px 16px;">
    <span style="color: white; font-weight: 600; font-family: system-ui, -apple-system, sans-serif; font-size: 14px; display: block;">English</span>
  </div>

  <!-- Inactive Link (Chinese) -->
  <a href="README.zh-TW.md" style="flex: 1; position: relative; z-index: 2; text-align: center; text-decoration: none; padding: 6px 16px; display: block;">
    <span style="color: #4b5563; font-weight: 500; font-family: system-ui, -apple-system, sans-serif; font-size: 14px;">繁體中文</span>
  </a>
</div>

Shows the experiment and GPU status of a training server on a phone home-screen widget, and sends a push notification when the GPUs go idle. A cron job on the server publishes a small JSON file to a secret GitHub Gist, and the phone widget reads it. The server never needs to accept incoming connections.

## Features

*   **No manual config per experiment**: Reads the state file written by the `expstat` daemon, so new experiments and queues appear on their own.
*   **Widget-ready fields**: `summary`, `gpu`, `e1` and `e2` are short, pre-formatted strings (one line per GPU); the widget just displays them.
*   **Health alerts**: Flags a job as *stalled* when its log has not changed for 30 minutes, and raises an alert when the `expstat` daemon stops updating.
*   **Quiet pushing**: Pushes only when the content changes, plus a heartbeat at least every 15 minutes, so the widget can tell the server is alive.
*   **GPU idle notification (optional)**: Sends an [ntfy](https://ntfy.sh) push when every GPU has been idle for 10 minutes, at most once an hour and 3 times a day.
*   **Local time**: All displayed times are UTC+8, although the server runs on UTC.
*   **No dependencies**: Python standard library only.

## Architecture

```text
 Server                                                    Phone
┌──────────────────────────────────────────────┐
│ expstat daemon ──► status/state.json         │
│                         │ (read every minute)│
│ cron ──► expstatus.py ──┤                    │
│                         ├─ PATCH ──► secret Gist status.json ──► home-screen widget
│                         └─ POST ───► ntfy.sh/<topic> ─────────► ntfy app notification
└──────────────────────────────────────────────┘
```

1.  The `expstat` daemon (a separate GPU job monitor, not included here) writes `status/state.json` about once a minute: GPUs, running jobs, progress, ETA, and queue step.
2.  `expstatus.py`, run by cron every minute, turns that into a short JSON file. It strips paths and PIDs, so nothing local leaves the server.
3.  The script hashes the content (excluding the timestamp and GPU numbers, which change all the time). It pushes to the Gist when the hash changes or 15 minutes have passed.
4.  If `secrets.json` contains `ntfy_topic`, the script also checks whether the GPUs are idle and sends a notification.
5.  Push history and idle-notification counters are kept in `~/.config/expstatus/state.json`.

## Project Structure

```text
.
├── expstatus.py      # The whole tool: build status JSON, push to Gist, idle notification
├── secrets.json      # gist_token and ntfy_topic (gitignored, chmod 600)
├── cron.log          # stderr of cron runs; empty means no errors (gitignored)
├── README.md         # English documentation
└── README.zh-TW.md   # Traditional Chinese documentation
```

## Output Format

`status.json` in the Gist:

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

| Field | Meaning |
|---|---|
| `updated` | Time of this run (UTC+8, `MM-DD HH:MM`); the widget can show it to tell whether the data is stale |
| `summary` | `N卡運行M實驗中` (N GPUs running M experiments); `GPU 閒置` (GPUs idle) when nothing runs; `expstat 沒在更新` (expstat not updating) when the daemon has stopped; `· K 需要看` (K need attention) is appended for stalled jobs |
| `alert` | `1` when something needs attention (stalled job or stopped daemon), else `0`; use it to colour the widget |
| `gpu` | One line of utilisation and memory for every GPU (5-minute average utilisation) |
| `e1`, `e2` | One line per running job: GPU, experiment, current step, progress, time left, and finish time |
| `exps`, `gpus` | The same data as arrays, for widgets that build their own layout |

## Setup

<details>
<summary><strong>Click to expand setup steps</strong></summary>

1.  **Prerequisites**
    *   Python 3.8+ on the server
    *   The `expstat` daemon running (it writes `status/state.json`; point the `EXPSTAT_STATE` environment variable at it, default `~/expstat/status/state.json`)
    *   A GitHub account

2.  **Create the Gist**
    *   Create a **secret** Gist at <https://gist.github.com> with one file named `status.json` (content `{}` is fine).
    *   Put the ID (the last part of the Gist URL) into `GIST_ID` in `expstatus.py`.

3.  **Create a token**
    *   GitHub → Settings → Developer settings → Personal access tokens.
    *   Classic token: tick only `gist`. Fine-grained token: set *Gists* to *Read and write*.

4.  **Write `secrets.json`** next to `expstatus.py`:
    ```json
    {
        "gist_token": "ghp_...",
        "ntfy_topic": "a-long-random-topic-name"
    }
    ```
    ```bash
    chmod 600 secrets.json   # the script refuses to run if group/others can read it
    ```
    Leave out `ntfy_topic` if you do not want idle notifications. Anyone who knows the topic name can read and send messages on it, so use a long random string.

5.  **Test**
    ```bash
    python3 expstatus.py --dry-run   # print the JSON, push nothing
    python3 expstatus.py             # push once; check the Gist
    ```

6.  **Schedule with cron** (`crontab -e`):
    ```cron
    EXPSTAT_STATE=/path/to/status/state.json
    * * * * * cd /path/to/exp_tracker && /usr/bin/python3 expstatus.py >> cron.log 2>&1
    ```

</details>

## Phone Setup

<details>
<summary><strong>Click to expand phone steps</strong></summary>

1.  **Widget**
    *   Use any widget app that can fetch JSON from a URL (for example Scriptable on iPhone or KWGT on Android).
    *   Data URL: `https://gist.githubusercontent.com/<user>/<GIST_ID>/raw/status.json`. Without a commit hash in the URL it always returns the latest version. GitHub caches it for a few minutes, so the widget can lag by about that much.
    *   Display `summary`, `gpu`, `e1`, `e2` and `updated`; use `alert` for a warning colour.

2.  **ntfy notifications**
    *   Install the **ntfy** app (Google Play / App Store, by Philipp C. Heckel).
    *   Tap **+**, enter the exact `ntfy_topic` value from `secrets.json`, keep the default server `ntfy.sh`, and tap **Subscribe**.
    *   ntfy.sh keeps messages for about 12 hours, so you should see recent messages right after subscribing. If you do, the topic is correct.
    *   Android: allow notifications, set battery usage to *Unrestricted*, and enable *Instant delivery* for the topic. iPhone: allow notifications for ntfy.

</details>

## Configuration

All settings are constants at the top of `expstatus.py`:

| Constant | Default | Meaning |
|---|---|---|
| `STALL_MIN` | 30 | Minutes without log changes before a running job is marked *stalled* |
| `DAEMON_STALE_MIN` | 10 | Minutes without `state.json` updates before the daemon is considered stopped |
| `FORCE_PUSH_MIN` | 15 | Heartbeat push interval when nothing changes |
| `IDLE_UTIL` / `IDLE_MEM_GB` | 10 / 2 | A GPU is idle when utilisation is below 10 % and memory below 2 GB |
| `IDLE_GPUS` | `[0, 1]` | Only these GPUs are checked for idleness; other GPUs are ignored |
| `IDLE_MIN_GPUS` | `None` | How many of `IDLE_GPUS` must be idle; `None` means all of them |
| `IDLE_GRACE_MIN` | 10 | Minutes of continuous idleness before notifying (avoids gaps between queue steps) |
| `IDLE_EVERY_MIN` | 60 | Minimum minutes between two notifications |
| `IDLE_MAX_PER_DAY` | 3 | Maximum notifications per day (UTC+8 date) |

## Troubleshooting

*   **Widget not updating**: Check that `cron.log` is empty and that `updated` in the Gist moves forward. `gist 推送失敗` (Gist push failed) in `cron.log` usually means the token expired or lacks Gist permission.
*   **Summary says `expstat 沒在更新`**: The `expstat` daemon has stopped; restart it.
*   **No ntfy notification**: Open the topic in the app. If the message is listed there, the problem is the phone's notification or battery settings. If not, the topic name does not match.
*   **Send a test notification**:
    ```bash
    python3 -c "import expstatus as e; e.notify(e.read_secret('ntfy_topic'), 'GPU idle', 'test')"
    ```

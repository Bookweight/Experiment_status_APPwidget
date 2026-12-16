#!/usr/bin/env python3
"""expstatus.py: 把實驗與 GPU 狀態寫成一份小 JSON，推到 secret gist；GPU 空閒時用 ntfy 通知（可選）。
實驗資料來自 expstat daemon 之 state.json；token 放同目錄 secrets.json。只用 Python 標準函式庫。用法：
    python3 expstatus.py --dry-run   # 只印出 JSON，不推送
    python3 expstatus.py             # 有變化或超過 15 分鐘才推送
"""
import argparse, hashlib, json, os, stat, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

# ===== 1. 依你的環境填這一段 =====================================
# 實驗資料直接讀 expstat daemon 每分鐘寫一次的 state.json，不用手動列實驗
EXPSTAT_STATE = os.environ.get("EXPSTAT_STATE", os.path.expanduser("~/expstat/status/state.json"))  # 可用環境變數覆寫
GIST_ID = "71619f40a1d77eb11f8ddfba503e82d9"                     # gist 網址最後那串
GIST_FILE = "status.json"                    # gist 裡的檔名
HERE = os.path.dirname(os.path.abspath(__file__))
SECRETS_FILE = os.path.join(HERE, "secrets.json")   # {"gist_token": ..., "ntfy_topic": ...}；chmod 600、不進 git
CONF_DIR = os.path.expanduser("~/.config/expstatus")  # 只放 state.json（推送紀錄）
TZ = timezone(timedelta(hours=8))   # 顯示時間一律 UTC+8（server 是 UTC）
STALL_MIN = 30          # 執行中但 log 超過幾分鐘沒動，標成「可能卡住」
DAEMON_STALE_MIN = 10   # state.json 超過幾分鐘沒更新，視為 expstat daemon 停了
FORCE_PUSH_MIN = 15     # 沒變化時，最多隔幾分鐘也推一次，讓手機知道 server 還活著
# 空閒通知（secrets.json 有 ntfy_topic 才會發）：GPU 使用率與顯存都低於門檻才算空閒
IDLE_UTIL = 10          # 使用率低於幾 %
IDLE_MEM_GB = 2         # 顯存用量低於幾 GB
IDLE_GPUS = [0, 1]      # 只拿這幾張卡判斷空閒（其他卡是別人的，不管）
IDLE_MIN_GPUS = None    # IDLE_GPUS 中幾張空閒才通知；None = 這幾張都要空閒，1 = 任一張空閒
IDLE_GRACE_MIN = 10     # 連續空閒幾分鐘才算數，避免佇列換工作的空檔誤報
IDLE_EVERY_MIN = 60     # 兩則通知至少隔幾分鐘
IDLE_MAX_PER_DAY = 3    # 一天最多幾則（以 UTC+8 日期計，跨日歸零）
# =================================================================

STATE_FILE = os.path.join(CONF_DIR, "state.json")


def hm(ts):
    return datetime.fromtimestamp(ts, TZ).strftime("%m-%d %H:%M")


def left(sec):
    sec = max(0, int(sec))
    return f"{sec // 3600}:{sec % 3600 // 60:02d}"


def load_expstat():
    """回傳 (state, 是否過期)。讀不到回傳 (None, True)。"""
    try:
        with open(EXPSTAT_STATE) as f:
            st = json.load(f)["state"]
    except (OSError, ValueError, KeyError):
        return None, True
    return st, time.time() - st.get("now", 0) > DAEMON_STALE_MIN * 60


def job_status(j, gpu, now):
    """一個 GPU 上的一個工作 → 小工具用的簡短資料（不含路徑、pid）。"""
    q = j.get("queue") or {}
    name = j.get("exp", "?").replace("exp/", "exp")
    label = q.get("cur_label") or j.get("kind") or j.get("cmd") or ""
    out = {"name": name, "label": label, "gpu": gpu, "state": "running", "pct": None, "eta": None, "left": None,
           "step": f"{q['step']}/{q['n_steps']}" if q.get("step") and q.get("n_steps") else None}
    if j.get("done") is not None and j.get("total"):
        out["pct"] = round(100 * j["done"] / j["total"])
    if j.get("eta"):
        out["eta"], out["left"] = hm(j["eta"]), left(j["eta"] - now)
    if (j.get("stale_s") or 0) > STALL_MIN * 60:
        out["state"] = "stalled"
    return out


def gpus_from(st):
    res = []
    for g in st.get("gpus", []):
        res.append({"i": g["index"], "util": g.get("util_avg", g.get("util", 0)),
                    "mem": round(g.get("mem_used", 0) / 1024), "memt": round(g.get("mem_total", 0) / 1024)})
    return res


LABEL = {"running": "執行中", "stalled": "可能卡住"}


def line(e):
    s = f"G{e['gpu']} {e['name']} {e['label']}"
    if e["pct"] is not None:
        s += f" {e['pct']}%"
    if e["state"] != "running":
        s += f" {LABEL[e['state']]}"
    elif e["left"]:
        s += f" 剩{e['left']}（{e['eta'][-5:]}）"
    return s


def build():
    now = time.time()
    st, stale = load_expstat()
    exps, g = [], []
    if st:
        g = gpus_from(st)
        for gpu in st.get("gpus", []):
            for j in gpu.get("jobs", []):
                exps.append(job_status(j, gpu["index"], now))
    n_bad = sum(e["state"] == "stalled" for e in exps) + (1 if stale else 0)
    if stale:
        summary = "expstat 沒在更新"
    elif not exps:
        summary = "GPU 閒置"
    else:
        n_gpu = len({e["gpu"] for e in exps})
        n_exp = len({e["name"] for e in exps})
        summary = f"{n_gpu}卡運行{n_exp}實驗中" + (f" · {n_bad} 需要看" if n_bad else "")
    if st and st.get("waiting"):
        summary += f" · {len(st['waiting'])} 等待中"
    data = {
        "updated": hm(now),
        "summary": summary,
        "alert": 1 if n_bad else 0,
        "gpu": " · ".join(f"GPU{x['i']} {x['util']}% {x['mem']}/{x['memt']}G" for x in g) or "GPU 讀不到",
    }
    for k in range(2):  # e1、e2 給小工具直接顯示，不用解析陣列（兩張卡，各一行）
        data[f"e{k+1}"] = line(exps[k]) if k < len(exps) else ""
    data["exps"] = exps
    data["gpus"] = g if not stale else []   # 過期的 GPU 數字不拿來判斷空閒
    return data


def read_secret(key):
    """從 secrets.json 讀一個值；沒有這個 key 回傳 None。"""
    st = os.stat(SECRETS_FILE)
    if st.st_mode & (stat.S_IRWXG | stat.S_IRWXO):
        sys.exit(f"{SECRETS_FILE} 權限太寬，請 chmod 600")
    with open(SECRETS_FILE) as f:
        return (json.load(f).get(key) or "").strip() or None


def http(req):
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status


def push_gist(payload):
    body = json.dumps({"files": {GIST_FILE: {"content": payload}}}).encode()
    req = urllib.request.Request(f"https://api.github.com/gists/{GIST_ID}", data=body, method="PATCH",
                                 headers={"Authorization": f"Bearer {read_secret('gist_token')}",
                                          "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28"})
    return http(req)


def notify(topic, title, msg):
    req = urllib.request.Request(f"https://ntfy.sh/{topic}", data=msg.encode(), method="POST",
                                 headers={"Title": title, "Tags": "zzz"})  # 標題保持 ASCII
    return http(req)


def idle_check(g, state, now):
    """回傳要發的通知內文，或 None。會更新 state 裡的 idle_since、idle_last、idle_day、idle_count。"""
    g = [x for x in g if x["i"] in IDLE_GPUS]   # 只看 IDLE_GPUS；讀不到的卡算不空閒
    idle = [x for x in g if x["util"] < IDLE_UTIL and x["mem"] < IDLE_MEM_GB]
    need = len(IDLE_GPUS) if IDLE_MIN_GPUS is None else IDLE_MIN_GPUS
    if not g or len(idle) < need:          # 讀不到 GPU 不算空閒
        state["idle_since"] = None
        return None
    if not state.get("idle_since"):
        state["idle_since"] = now
    day = datetime.fromtimestamp(now, TZ).strftime("%Y-%m-%d")
    if state.get("idle_day") != day:
        state["idle_day"], state["idle_count"] = day, 0
    if now - state["idle_since"] < IDLE_GRACE_MIN * 60:
        return None
    if now - state.get("idle_last", 0) < IDLE_EVERY_MIN * 60:
        return None
    if state["idle_count"] >= IDLE_MAX_PER_DAY:
        return None
    state["idle_last"] = now
    state["idle_count"] += 1
    mins = int((now - state["idle_since"]) / 60)
    names = "、".join(f"GPU{x['i']}" for x in idle)
    return f"{names} 已空閒 {mins} 分鐘（今天第 {state['idle_count']}/{IDLE_MAX_PER_DAY} 則）"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    data = build()
    payload = json.dumps(data, ensure_ascii=False, indent=1)
    if args.dry_run:
        print(payload)
        return
    os.makedirs(CONF_DIR, mode=0o700, exist_ok=True)
    try:
        with open(STATE_FILE) as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    now = time.time()
    core = {k: v for k, v in data.items() if k not in ("updated", "gpu", "gpus")}
    h = hashlib.sha256(json.dumps(core, sort_keys=True).encode()).hexdigest()
    if h != state.get("hash") or now - state.get("pushed", 0) > FORCE_PUSH_MIN * 60:
        try:
            push_gist(payload)
            state.update(hash=h, pushed=now)
        except Exception as err:  # 推送失敗不影響空閒通知，錯誤寫進 cron.log
            print(time.strftime("%F %T"), "gist 推送失敗:", err, file=sys.stderr)
    topic = read_secret("ntfy_topic")
    if topic:                               # secrets.json 沒有 ntfy_topic 就不發通知
        msg = idle_check(data["gpus"], state, now)
        if msg:
            try:
                notify(topic, "GPU idle", msg)
            except Exception as err:  # 沒送出就不算進今天的額度，下次再試
                state["idle_count"] -= 1
                state["idle_last"] = 0
                print(time.strftime("%F %T"), "ntfy 通知失敗:", err, file=sys.stderr)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f)


if __name__ == "__main__":
    main()

"""'''
[DNA_TAG]
ORIGIN: Moto4_A9
PILLAR: valet_concierge
PATH: nathubtoo.py
LAST_SYNC: 2026-08-02T01:13:00Z
[/DNA_TAG]
'''
#!/usr/bin/env python3
'''
NatHub \u2014 Natural Language Hub
The nerve system. Ground upward.
Wires: aFirefly | ZeroClaw | Molt | Forge
'''

import os
import sys
import json
import time
import subprocess
import threading
import argparse
import datetime
import requests
from pathlib import Path

# \u2500\u2500 Paths \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
SDCARD       = Path(os.getenv("SDCARD", "$HOME"))
ROOT         = SDCARD / "root_2026"
OPENCLAW_DIR = Path.home() / ".openclaw"
FIREFLY_DIR  = ROOT / "aFiREFLY_agent" / "aFiREFLY"
CRON_FILE    = OPENCLAW_DIR / "cron" / "jobs.json"
LOG_DIR      = ROOT / "logs"
NATHUB_LOG   = LOG_DIR / "nathub.log"

# \u2500\u2500 Model config (OpenRouter first, Ollama fallback) \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "mistralai/mistral-7b-instruct"
OLLAMA_URL   = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "dolphin-phi:2.7b"

# \u2500\u2500 ANSI colors \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
R  = "\033[0m"
B  = "\033[1m"
DIM= "\033[2m"
CR = "\033[91m"   # red
CG = "\033[92m"   # green
CY = "\033[93m"   # yellow
CB = "\033[94m"   # blue
CM = "\033[95m"   # magenta
CC = "\033[96m"   # cyan
CT = "\033[38;5;130m"  # tan/brown

# \u2500\u2500 Swarm state \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
_state = {
    "agents": 0,
    "molt_cycles": 0,
    "outputs": 0,
    "errors": 0,
    "start": time.time(),
    "active_model": "unknown",
    "firefly_targets": [],
}

# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# STARTUP BANNERS
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def dickbutt_walk():
    '''Non-negotiable.'''
    frames = [
        "  >(.)__ ",
        "   (___/  ",
        "  >(.)__  ~walk~",
        "   (___/        ",
    ]
    for _ in range(2):
        for f in frames:
            sys.stdout.write(f"\r{CM}{f}{R}   ")
            sys.stdout.flush()
            time.sleep(0.18)
    print(f"\r{DIM}  (he was here){R}          ")


def banner():
    print(f'''
{CT}{B}
  \u2588\u2588\u2588\u2557   \u2588\u2588\u2557 \u2588\u2588\u2588\u2588\u2588\u2557 \u2588\u2588\u2588\u2588\u2588\u2588\u2588\u2588\u2557\u2588\u2588\u2557  \u2588\u2588\u2557\u2588\u2588\u2557   \u2588\u2588\u2557\u2588\u2588\u2588\u2588\u2588\u2588\u2557
  \u2588\u2588\u2588\u2588\u2557  \u2588\u2588\u2551\u2588\u2588\u2554\u2550\u2550\u2588\u2588\u2557\u255a\u2550\u2550\u2588\u2588\u2554\u2550\u2550\u255d\u2588\u2588\u2551  \u2588\u2588\u2551\u2588\u2588\u2551   \u2588\u2588\u2551\u2588\u2588\u2554\u2550\u2550\u2588\u2588\u2557
  \u2588\u2588\u2554\u2588\u2588\u2557 \u2588\u2588\u2551\u2588\u2588\u2588\u2588\u2588\u2588\u2588\u2551   \u2588\u2588\u2551   \u2588\u2588\u2588\u2588\u2588\u2588\u2588\u2551\u2588\u2588\u2551   \u2588\u2588\u2551\u2588\u2588\u2588\u2588\u2588\u2588\u2554\u255d
  \u2588\u2588\u2551\u255a\u2588\u2588\u2557\u2588\u2588\u2551\u2588\u2588\u2554\u2550\u2550\u2588\u2588\u2551   \u2588\u2588\u2551   \u2588\u2588\u2554\u2550\u2550\u2588\u2588\u2551\u2588\u2588\u2551   \u2588\u2588\u2551\u2588\u2588\u2554\u2550\u2550\u2588\u2588\u2557
  \u2588\u2588\u2551 \u255a\u2588\u2588\u2588\u2588\u2551\u2588\u2588\u2551  \u2588\u2588\u2551   \u2588\u2588\u2551   \u2588\u2588\u2551  \u2588\u2588\u2551\u255a\u2588\u2588\u2588\u2588\u2588\u2588\u2554\u255d\u2588\u2588\u2588\u2588\u2588\u2588\u2554\u255d
  \u255a\u2550\u255d  \u255a\u2550\u2550\u2550\u255d\u255a\u2550\u255d  \u255a\u2550\u255d   \u255a\u2550\u255d   \u255a\u2550\u255d  \u255a\u2550\u255d \u255a\u2550\u2550\u2550\u2550\u2550\u255d \u255a\u2550\u2550\u2550\u2550\u2550\u255d{R}
{DIM}  Natural Language Hub  /  Ground Upward  /  v0.nathub{R}
{DIM}  aFirefly \u00b7 ZeroClaw \u00b7 Molt \u00b7 Forge{R}
''')


def c3po_boot(dev=False):
    if not dev:
        return
    print(f"{CY}{B}[C-3PO]{R}{CY} Oh thank the Maker \u2014 NatHub is initializing.")
    print(f"{CY}[C-3PO]{R}{DIM} I am fluent in over six million error messages.")
    print(f"        Scanning for broken pipes, missing mounts, and Ollama being Ollama...{R}")
    time.sleep(0.6)


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# MODEL LAYER \u2014 OpenRouter first, Ollama fallback
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def query_openrouter(prompt):
    if not OPENROUTER_KEY:
        return None
    try:
        resp = requests.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {OPENROUTER_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": OPENROUTER_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 512,
            },
            timeout=15,
        )
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        _state["active_model"] = f"openrouter/{OPENROUTER_MODEL}"
        _state["outputs"] += 1
        return text
    except Exception as e:
        log_event("warn", f"[OPENROUTER] Failed: {e}")
        return None


def query_ollama(prompt):
    try:
        resp = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=30,
        )
        text = resp.json().get("response", "")
        _state["active_model"] = f"ollama/{OLLAMA_MODEL}"
        _state["outputs"] += 1
        return text
    except Exception as e:
        log_event("err", f"[OLLAMA] Still gay. {e}")
        _state["errors"] += 1
        return None


def query(prompt):
    result = query_openrouter(prompt)
    if result:
        return result
    log_event("warn", "[MODEL] OpenRouter unavailable. Falling back to Ollama.")
    result = query_ollama(prompt)
    if result:
        return result
    _state["errors"] += 1
    return "[NatHub] No model responded. Check OpenRouter key or Ollama status."


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# ZEROCLAW \u2014 cron job wiring
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def load_cron():
    if not CRON_FILE.exists():
        return {"version": 1, "jobs": []}
    with open(CRON_FILE) as f:
        return json.load(f)


def save_cron(data):
    CRON_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CRON_FILE, "w") as f:
        json.dump(data, f, indent=2)


def cron_add(name, cmd, schedule="0 * * * *"):
    data = load_cron()
    job = {
        "id": name.lower().replace(" ", "_"),
        "name": name,
        "command": cmd,
        "schedule": schedule,
        "created": datetime.datetime.now().isoformat(),
        "enabled": True,
    }
    data["jobs"] = [j for j in data["jobs"] if j["id"] != job["id"]]
    data["jobs"].append(job)
    save_cron(data)
    log_event("ok", f"[ZEROCLAW] Job wired: {name} @ {schedule}")
    print(f"{CG}[ZeroClaw]{R} Job registered: {B}{name}{R} ({schedule})")


def cron_list():
    data = load_cron()
    jobs = data.get("jobs", [])
    if not jobs:
        print(f"{DIM}[ZeroClaw] No jobs wired. Use: nathub cron add{R}")
        return
    print(f"\n{CT}{B}ZeroClaw Cron Jobs{R}")
    print(f"{DIM}{'\u2500'*50}{R}")
    for j in jobs:
        status = f"{CG}ON{R}" if j.get("enabled") else f"{CR}OFF{R}"
        print(f"  {status}  {B}{j['name']}{R}")
        print(f"      {DIM}{j['schedule']}  \u2192  {j['command']}{R}")
    print()


def cron_sync_system():
    '''Push ZeroClaw jobs into actual system crontab.'''
    data = load_cron()
    jobs = [j for j in data.get("jobs", []) if j.get("enabled")]
    if not jobs:
        print(f"{CY}[ZeroClaw] No jobs to sync.{R}")
        return
    lines = []
    for j in jobs:
        lines.append(f"{j['schedule']}  {j['command']}  # nathub:{j['id']}")
    # Read existing crontab, strip old nathub lines, append new
    try:
        existing = subprocess.check_output(["crontab", "-l"], stderr=subprocess.DEVNULL).decode()
    except subprocess.CalledProcessError:
        existing = ""
    clean = [l for l in existing.splitlines() if "# nathub:" not in l]
    new_crontab = "\n".join(clean + lines) + "\n"
    proc = subprocess.Popen(["crontab", "-"], stdin=subprocess.PIPE)
    proc.communicate(new_crontab.encode())
    log_event("ok", f"[ZEROCLAW] Synced {len(jobs)} jobs to system crontab.")
    print(f"{CG}[ZeroClaw]{R} {len(jobs)} jobs synced to crontab.")


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# MOLT \u2014 agent cycle engine
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def molt_spawn(task, model_hint=None):
    _state["agents"] += 1
    agent_id = f"molt_{int(time.time())}"
    log_event("info", f"[MOLT] Spawning agent {agent_id} \u2192 {task[:60]}")
    print(f"{CB}[Molt]{R} Agent {DIM}{agent_id}{R} spawned \u2192 {task[:60]}")

    result = query(task)

    _state["molt_cycles"] += 1
    _state["agents"] = max(0, _state["agents"] - 1)
    log_event("ok", f"[MOLT] Cycle complete. Agent {agent_id} done.")
    print(f"{CG}[Molt]{R} Cycle {_state['molt_cycles']} complete.")
    return result


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# aFIREFLY \u2014 scout dispatch
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def firefly_scout(target, simulate=False):
    scout = FIREFLY_DIR / "scout.py"
    if not scout.exists():
        log_event("err", f"[FIREFLY] scout.py not found at {scout}")
        print(f"{CR}[aFirefly]{R} scout.py missing at {scout}")
        _state["errors"] += 1
        return
    cmd = ["python", str(scout), f"--target={target}"]
    if simulate:
        cmd.append("--simulate")
    log_event("info", f"[FIREFLY] Scout dispatched \u2192 {target}")
    print(f"{CM}[aFirefly]{R} Scout \u2192 {B}{target}{R}")
    _state["agents"] += 1
    result = subprocess.run(cmd, cwd=str(FIREFLY_DIR), capture_output=True, text=True)
    _state["agents"] = max(0, _state["agents"] - 1)
    _state["outputs"] += 1
    if result.returncode == 0:
        log_event("ok", f"[FIREFLY] Scout complete: {target}")
        print(f"{CG}[aFirefly]{R} Complete: {target}")
        print(result.stdout)
    else:
        log_event("err", f"[FIREFLY] Scout error: {result.stderr[:120]}")
        print(f"{CR}[aFirefly]{R} Error: {result.stderr[:120]}")
        _state["errors"] += 1


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# LOGGING
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def log_event(level, msg):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts}  [{level.upper()}]  {msg}\n"
    with open(NATHUB_LOG, "a") as f:
        f.write(line)


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# STATUS TICKER
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def status():
    elapsed = int(time.time() - _state["start"])
    h = elapsed // 3600
    m = (elapsed % 3600) // 60
    s = elapsed % 60
    runtime = f"{h:02d}:{m:02d}:{s:02d}"
    print(f'''
{CT}{B}\u2500\u2500 NatHub Status \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500{R}
  Model       {B}{_state['active_model']}{R}
  Runtime     {B}{runtime}{R}
  Agents      {B}{_state['agents']}{R} active
  Molt cycles {B}{_state['molt_cycles']}{R}
  Outputs     {B}{_state['outputs']}{R}
  Errors      {CR if _state['errors'] else CG}{_state['errors']}{R}
{CT}\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500{R}
''')


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# INTERACTIVE SHELL
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def repl(dev=False):
    print(f"{CG}[NatHub]{R} Shell active. Type {B}help{R} or a natural language prompt.")
    print(f"{DIM}  Commands: help \u00b7 status \u00b7 scout <target> \u00b7 molt <task> \u00b7 cron \u00b7 exit{R}\n")
    while True:
        try:
            raw = input(f"{CT}nathub{R} {DIM}\u203a{R} ").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{DIM}[NatHub] Signing off. ZeroClaw holds the line.{R}")
            break
        if not raw:
            continue
        parts = raw.split()
        cmd = parts[0].lower()

        if cmd in ("exit", "quit", "q"):
            print(f"{DIM}[NatHub] Vapor safety active. Index preserved.{R}")
            break
        elif cmd == "help":
            print(f'''
{CT}{B}NatHub Commands{R}
  {B}status{R}              \u2014 runtime stats
  {B}scout <target>{R}      \u2014 dispatch aFirefly scout
  {B}scout sim <target>{R}  \u2014 simulate scout (no network)
  {B}molt <task>{R}         \u2014 spawn a Molt agent cycle
  {B}cron{R}                \u2014 list ZeroClaw jobs
  {B}cron add{R}            \u2014 wire a new cron job
  {B}cron sync{R}           \u2014 push jobs to system crontab
  {B}log{R}                 \u2014 tail nathub log
  {B}<anything else>{R}     \u2014 send to model
''')
        elif cmd == "status":
            status()
        elif cmd == "scout":
            if len(parts) < 2:
                print(f"{CY}Usage: scout <target> or scout sim <target>{R}")
            elif parts[1] == "sim" and len(parts) > 2:
                firefly_scout(parts[2], simulate=True)
            else:
                firefly_scout(parts[1])
        elif cmd == "molt":
            if len(parts) < 2:
                print(f"{CY}Usage: molt <task description>{R}")
            else:
                task = " ".join(parts[1:])
                result = molt_spawn(task)
                print(f"\n{result}\n")
        elif cmd == "cron":
            sub = parts[1] if len(parts) > 1 else "list"
            if sub == "list" or sub == "":
                cron_list()
            elif sub == "add":
                name = input("  Job name: ").strip()
                cmd_str = input("  Command:  ").strip()
                sched = input("  Schedule (cron, default hourly): ").strip() or "0 * * * *"
                cron_add(name, cmd_str, sched)
            elif sub == "sync":
                cron_sync_system()
            else:
                cron_list()
        elif cmd == "log":
            if NATHUB_LOG.exists():
                lines = NATHUB_LOG.read_text().splitlines()[-30:]
                print("\n".join(lines))
            else:
                print(f"{DIM}No log yet.{R}")
        else:
            # Natural language \u2192 model
            result = query(raw)
            print(f"\n{result}\n")


# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500
# ENTRY
# \u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500

def main():
    parser = argparse.ArgumentParser(
        prog="nathub",
        """
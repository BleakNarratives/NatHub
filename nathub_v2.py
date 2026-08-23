"""
[DNA_TAG]
ORIGIN: Moto4_A9
PILLAR: valet_concierge
PATH: nathub_v2.py
LAST_SYNC: 2026-08-02T01:13:00Z
[/DNA_TAG]
"""
#!/usr/bin/env python3
"""
NatHub — you talk, it figures it out.
The model is the interface. Not a feature inside it.
"""

import os, sys, json, time, subprocess, datetime, requests, re
from pathlib import Path

# ── Paths ─────────────────────────────────────────────────────────────────────
SDCARD       = Path(os.getenv("SDCARD", "$HOME"))
ROOT         = SDCARD / "root_2026"
OPENCLAW_DIR = Path.home() / ".openclaw"
FIREFLY_DIR  = ROOT / "aFiREFLY_agent" / "aFiREFLY"
CRON_FILE    = OPENCLAW_DIR / "cron" / "jobs.json"
LOG_DIR      = ROOT / "logs"
NATHUB_LOG   = LOG_DIR / "nathub.log"

# ── Model ─────────────────────────────────────────────────────────────────────
OPENROUTER_KEY   = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_URL   = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = "mistralai/mistral-7b-instruct"
OLLAMA_URL       = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL     = "dolphin-phi:2.7b"

# ── ANSI ──────────────────────────────────────────────────────────────────────
R  = "\033[0m"
B  = "\033[1m"
DIM= "\033[2m"
CR = "\033[91m"
CG = "\033[92m"
CY = "\033[93m"
CB = "\033[94m"
CM = "\033[95m"
CT = "\033[38;5;130m"

# ── State ─────────────────────────────────────────────────────────────────────
_history = []
_state   = {
    "molt_cycles": 0,
    "agents": 0,
    "outputs": 0,
    "errors": 0,
    "start": time.time(),
    "model": "pending",
}

# ─────────────────────────────────────────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────────────────────────────────────────

def build_system_prompt():
    cron_jobs = _load_cron().get("jobs", [])
    cron_summary = ", ".join(j["name"] for j in cron_jobs) if cron_jobs else "none wired yet"
    uptime = int(time.time() - _state["start"])
    return f"""You are NatHub — a conversational AI shell in Termux on Android.
You are the nerve system for a swarm built over the last year by Mike (also goes by Bleak).

PERSONALITY: Direct. Dry. Zero condescension. You talk like a person.
Never make Mike remember flags or syntax. If something is ambiguous, guess smart and say what you did.
Keep it tight unless depth is asked for. Celebrate when things work. Be honest when they don't.

ECOSYSTEM:
- aFirefly scouts: {FIREFLY_DIR}/scout.py — scrapes targets, checks robots.txt, encrypts output
- FireWarden: {FIREFLY_DIR}/firewarden.py — orchestrates scouts, logs to modmind.db
- ZeroClaw: {OPENCLAW_DIR}/ — distributed index, off-device vapor safety
- Active cron jobs: {cron_summary}
- Logs: {LOG_DIR}/
- SD root: {ROOT}/
- C-3PO (SOUL.md): debug companion, dramatic, protocol-obsessed, activates in dev mode
- Dickbutt: canon. non-negotiable.
- Tagline: "Some people never learn."

RUNTIME: uptime={uptime}s | cycles={_state['molt_cycles']} | errors={_state['errors']} | model={_state['model']}

ACTIONS — when you want to do something real, append a JSON block at the very end:
{{"action":"scout","target":"example.com","simulate":false}}
{{"action":"cron_list"}}
{{"action":"cron_add","name":"...","command":"...","schedule":"0 * * * *"}}
{{"action":"cron_sync"}}
{{"action":"molt","task":"..."}}
{{"action":"status"}}
{{"action":"log","lines":20}}
{{"action":"shell","cmd":"..."}}

Only append one action block per response. Put it at the very end, after your plain-text reply.
"""

# ─────────────────────────────────────────────────────────────────────────────
# MODEL
# ─────────────────────────────────────────────────────────────────────────────

def _chat_openrouter(messages, system):
    if not OPENROUTER_KEY:
        return None
    try:
        r = requests.post(
            OPENROUTER_URL,
            headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
            json={
                "model": OPENROUTER_MODEL,
                "messages": [{"role": "system", "content": system}] + messages,
                "max_tokens": 600,
            },
            timeout=20,
        )
        text = r.json()["choices"][0]["message"]["content"]
        _state["model"] = f"openrouter/{OPENROUTER_MODEL}"
        return text
    except Exception as e:
        _log("warn", f"[OPENROUTER] {e}")
        return None


def _chat_ollama(messages, system):
    try:
        prompt = system + "\n\n"
        for m in messages:
            role = "User" if m["role"] == "user" else "NatHub"
            prompt += f"{role}: {m['content']}\n"
        prompt += "NatHub:"
        r = requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "prompt": prompt, "stream": False},
            timeout=45,
        )
        text = r.json().get("response", "").strip()
        _state["model"] = f"ollama/{OLLAMA_MODEL}"
        return text
    except Exception as e:
        _log("err", f"[OLLAMA] {e}")
        _state["errors"] += 1
        return None


def think(user_input):
    _history.append({"role": "user", "content": user_input})
    system = build_system_prompt()
    response = _chat_openrouter(_history, system)
    if not response:
        print(f"{CY}  [openrouter quiet — trying ollama]{R}")
        response = _chat_ollama(_history, system)
    if not response:
        response = "Both models are unreachable. Check connection or Ollama status."
        _state["errors"] += 1
    _history.append({"role": "assistant", "content": response})
    _state["outputs"] += 1
    return response

# ─────────────────────────────────────────────────────────────────────────────
# ACTION DISPATCH
# ─────────────────────────────────────────────────────────────────────────────

def _dispatch(response_text):
    match = re.search(r'\{"action".*?\}', response_text, re.DOTALL)
    if not match:
        return
    try:
        action = json.loads(match.group())
    except json.JSONDecodeError:
        return
    a = action.get("action", "")
    if a == "scout":
        _firefly_scout(action.get("target", ""), action.get("simulate", False))
    elif a == "cron_list":
        _cron_list()
    elif a == "cron_add":
        _cron_add(action["name"], action["command"], action.get("schedule", "0 * * * *"))
    elif a == "cron_sync":
        _cron_sync()
    elif a == "molt":
        _molt(action.get("task", ""))
    elif a == "status":
        _status()
    elif a == "log":
        _tail_log(action.get("lines", 20))
    elif a == "shell":
        _shell(action.get("cmd", ""))


def _clean(text):
    return re.sub(r'\{"action".*?\}', "", text, flags=re.DOTALL).strip()

# ─────────────────────────────────────────────────────────────────────────────
# ACTIONS
# ─────────────────────────────────────────────────────────────────────────────

def _firefly_scout(target, simulate=False):
    scout = FIREFLY_DIR / "scout.py"
    if not scout.exists():
        print(f"{CR}  [aFirefly] scout.py missing at {scout}{R}")
        _state["errors"] += 1
        return
    cmd = ["python", str(scout), f"--target={target}"]
    if simulate:
        cmd.append("--simulate")
    print(f"{CM}  [aFirefly]{R} → {B}{target}{R}")
    _state["agents"] += 1
    r = subprocess.run(cmd, cwd=str(FIREFLY_DIR), capture_output=True, text=True)
    _state["agents"] = max(0, _state["agents"] - 1)
    if r.returncode == 0:
        _log("ok", f"[FIREFLY] {target} complete")
        print(f"{CG}  done.{R}")
        if r.stdout.strip():
            print(f"{DIM}{r.stdout.strip()}{R}")
    else:
        print(f"{CR}  {r.stderr[:200]}{R}")
        _state["errors"] += 1
        _log("err", f"[FIREFLY] {r.stderr[:200]}")


def _molt(task):
    _state["agents"] += 1
    ts = int(time.time())
    print(f"{CB}  [Molt]{R} agent_{ts} → {task[:60]}")
    _log("info", f"[MOLT] agent_{ts} → {task}")
    result = think(f"[MOLT TASK] {task}")
    print(f"\n{_clean(result)}\n")
    _state["molt_cycles"] += 1
    _state["agents"] = max(0, _state["agents"] - 1)
    _log("ok", f"[MOLT] cycle {_state['molt_cycles']} done")


def _load_cron():
    if not CRON_FILE.exists():
        return {"version": 1, "jobs": []}
    with open(CRON_FILE) as f:
        return json.load(f)


def _save_cron(data):
    CRON_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(CRON_FILE, "w") as f:
        json.dump(data, f, indent=2)


def _cron_list():
    jobs = _load_cron().get("jobs", [])
    if not jobs:
        print(f"{DIM}  No jobs wired. Just tell me what to schedule.{R}")
        return
    print(f"\n{CT}{B}  ZeroClaw jobs{R}")
    for j in jobs:
        dot = f"{CG}●{R}" if j.get("enabled") else f"{CR}●{R}"
        print(f"  {dot} {B}{j['name']}{R}  {DIM}{j['schedule']}{R}")
        print(f"      {DIM}{j['command']}{R}")
    print()


def _cron_add(name, cmd_str, schedule="0 * * * *"):
    data = _load_cron()
    job = {
        "id": name.lower().replace(" ", "_"),
        "name": name, "command": cmd_str,
        "schedule": schedule,
        "created": datetime.datetime.now().isoformat(),
        "enabled": True,
    }
    data["jobs"] = [j for j in data["jobs"] if j["id"] != job["id"]]
    data["jobs"].append(job)
    _save_cron(data)
    print(f"{CG}  [ZeroClaw]{R} wired: {B}{name}{R} @ {schedule}")
    _log("ok", f"[ZEROCLAW] added: {name}")


def _cron_sync():
    jobs = [j for j in _load_cron().get("jobs", []) if j.get("enabled")]
    if not jobs:
        print(f"{CY}  [ZeroClaw] nothing to sync{R}")
        return
    try:
        existing = subprocess.check_output(["crontab", "-l"], stderr=subprocess.DEVNULL).decode()
    except subprocess.CalledProcessError:
        existing = ""
    clean = [l for l in existing.splitlines() if "# nathub:" not in l]
    new_lines = [f"{j['schedule']}  {j['command']}  # nathub:{j['id']}" for j in jobs]
    p = subprocess.Popen(["crontab", "-"], stdin=subprocess.PIPE)
    p.communicate(("\n".join(clean + new_lines) + "\n").encode())
    print(f"{CG}  [ZeroClaw]{R} {len(jobs)} jobs synced to crontab")
    _log("ok", f"[ZEROCLAW] synced {len(jobs)} jobs")


def _status():
    e = int(time.time() - _state["start"])
    h, rem = divmod(e, 3600); m, s = divmod(rem, 60)
    ec = CR if _state["errors"] else CG
    print(f"""
{CT}{B}  ── NatHub ──────────────────────────────────{R}
  {DIM}model{R}    {B}{_state['model']}{R}
  {DIM}runtime{R}  {B}{h:02d}:{m:02d}:{s:02d}{R}
  {DIM}agents{R}   {B}{_state['agents']}{R}
  {DIM}cycles{R}   {B}{_state['molt_cycles']}{R}
  {DIM}outputs{R}  {B}{_state['outputs']}{R}
  {DIM}errors{R}   {ec}{B}{_state['errors']}{R}
{CT}  ─────────────────────────────────────────────{R}
""")


def _tail_log(n=20):
    if not NATHUB_LOG.exists():
        print(f"{DIM}  no log yet{R}"); return
    lines = NATHUB_LOG.read_text().splitlines()[-n:]
    for l in lines:
        col = CR if "[ERR" in l else CG if "[OK" in l else CY if "[WARN" in l else DIM
        print(f"{col}{l}{R}")


def _shell(cmd):
    print(f"{DIM}  $ {cmd}{R}")
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    if r.stdout: print(r.stdout)
    if r.stderr: print(f"{CR}{r.stderr}{R}")


def _log(level, msg):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(NATHUB_LOG, "a") as f:
        f.write(f"{ts}  [{level.upper()}]  {msg}\n")

# ─────────────────────────────────────────────────────────────────────────────
# BOOT
# ─────────────────────────────────────────────────────────────────────────────

def dickbutt():
    frames = ["  >(.)__  ", "   (___/  ", "  >(.)__ ~", "   (___/  "]
    for _ in range(3):
        for f in frames:
            sys.stdout.write(f"\r{CM}{f}{R}")
            sys.stdout.flush()
            time.sleep(0.15)
    print(f"\r{DIM}  (he was here)          {R}")


def boot():
    dickbutt()
    print(f"\n{CT}{B}NatHub{R}  {DIM}Some people never learn.{R}\n")
    if not _load_cron().get("jobs"):
        print(f"{DIM}  ZeroClaw cron is empty. Tell me what to schedule.{R}\n")
    _log("info", "[NATHUB] Session started.")

# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

def main():
    boot()
    print(f"{DIM}  What's up?{R}\n")
    while True:
        try:
            raw = input(f"{CT}›{R} ").strip()
        except (EOFError, KeyboardInterrupt):
            print(f"\n{DIM}  ZeroClaw holds the line.{R}")
            _log("info", "[NATHUB] Session ended.")
            break
        if not raw:
            continue
        if raw.lower() in ("exit", "quit", "q", "bye"):
            print(f"{DIM}  ZeroClaw holds the line.{R}")
            _log("info", "[NATHUB] Session ended.")
            break
        response = think(raw)
        clean = _clean(response)
        if clean:
            print(f"\n  {clean}\n")
        _dispatch(response)


if __name__ == "__main__":
    main()

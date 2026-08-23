"""
[DNA_TAG]
ORIGIN: Moto4_A9 → Crostini-Chromebook
PILLAR: valet_concierge → rootbase-engine-room
PATH: nathub.py
LAST_SYNC: 2026-08-23T00:00:00Z
[/DNA_TAG]
"""
#!/usr/bin/env python3
"""
NatHub — Natural Language Hub
Canonical conversational shell. Wired to the engine room bus.
Wires: aFirefly | ZeroClaw | Molt | Forge | integration_bus
"""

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

HOME = Path.home()

# ── Paths ────────────────────────────────────────────────────────────────────
SDCARD       = Path(os.getenv("SDCARD", str(HOME)))
ROOT         = HOME  # Crostini: home is the root of the workspace
OPENCLAW_DIR = HOME / ".openclaw"
FIREFLY_DIR  = Path(os.getenv("FIREFLY_DIR", str(HOME / "Official-Vertical-AI-Boardroom")))
CRON_FILE    = OPENCLAW_DIR / "cron" / "jobs.json"
LOG_DIR      = HOME / "NatHub" / "logs"
NATHUB_LOG   = LOG_DIR / "nathub.log"

# ── Engine room bus (RootBase integration_bus) ──────────────────────────────
ROOTBASE_DIR = HOME / "RootBase"
if str(ROOTBASE_DIR) not in sys.path:
    sys.path.insert(0, str(ROOTBASE_DIR))
try:
    from integration_bus import MessageBus, MessageRouter
    BUS = MessageBus("nathub")
    ROUTER = MessageRouter()
    BUS_AVAILABLE = True
    ROUTER.register_capability("conversation", "nathub")
    ROUTER.register_capability("nathub_request", "nathub")
except Exception as bus_err:
    BUS = None
    ROUTER = None
    BUS_AVAILABLE = False
    BUS_ERR = str(bus_err)

# ── Model config (OpenRouter Qwen first, Groq fallback, Ollama last) ─────────
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "qwen/qwen3-8b")
GROQ_URL   = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "qwen/qwen3.6-27b"  # verified accessible on this key (2026-08-23)
OLLAMA_URL   = "http://127.0.0.1:11434/api/generate"
OLLAMA_MODEL = "dolphin-phi:2.7b"

# ── ANSI colors ───────────────────────────────────────────────────────────────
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

# ── Swarm state ───────────────────────────────────────────────────────────────
_state = {
    "agents": 0,
    "molt_cycles": 0,
    "outputs": 0,
    "errors": 0,
    "start": time.time(),
    "active_model": "unknown",
    "firefly_targets": [],
}

# ─────────────────────────────────────────────────────────────────────────────
# STARTUP BANNERS
# ─────────────────────────────────────────────────────────────────────────────

def dickbutt_walk():
    """Non-negotiable."""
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
    print(f"""
{CT}{B}
  ███╗   ██╗ █████╗ ████████╗██╗  ██╗██╗   ██╗██████╗
  ████╗  ██║██╔══██╗╚══██╔══╝██║  ██║██║   ██║██╔══██╗
  ██╔██╗ ██║███████║   ██║   ███████║██║   ██║██████╔╝
  ██║╚██╗██║██╔══██║   ██║   ██╔══██║██║   ██║██╔══██╗
  ██║ ╚████║██║  ██║   ██║   ██║  ██║╚██████╔╝██████╔╝
  ╚═╝  ╚═══╝╚═╝  ╚═╝   ╚═╝   ╚═╝  ╚═╝ ╚═════╝ ╚═════╝{R}
{DIM}  Natural Language Hub  /  Ground Upward  /  v0.nathub{R}
{DIM}  aFirefly · ZeroClaw · Molt · Forge{R}
""")


def c3po_boot(dev=False):
    if not dev:
        return
    print(f"{CY}{B}[C-3PO]{R}{CY} Oh thank the Maker — NatHub is initializing.")
    print(f"{CY}[C-3PO]{R}{DIM} I am fluent in over six million error messages.")
    print(f"        Scanning for broken pipes, missing mounts, and Ollama being Ollama...{R}")
    time.sleep(0.6)


# ─────────────────────────────────────────────────────────────────────────────
# MODEL LAYER — OpenRouter first, Ollama fallback
# ─────────────────────────────────────────────────────────────────────────────

def _vault_key(provider):
    """Pull a token from ~/.concierge/vault.json (ecosystem convention)."""
    try:
        vault_path = HOME / ".concierge" / "vault.json"
        if not vault_path.exists():
            return ""
        vault = json.loads(vault_path.read_text())
        entry = vault.get(provider, {})
        if isinstance(entry, dict):
            return entry.get("token", "")
        return str(entry) if entry else ""
    except Exception:
        return ""


def _openrouter_key():
    return OPENROUTER_KEY or _vault_key("OPENROUTER") or _vault_key("OPENROUTER_API_KEY")


def _groq_key():
    return os.getenv("GROQ_API_KEY", "") or _vault_key("GROQ")


def _strip_think(text: str) -> str:
    """Remove reasoning-model <think> blocks from output (qwen3.6 emits them).

    Handles complete blocks and unterminated ones (truncated at max_tokens
    with an opening tag but no closing tag), and collapses whitespace left
    by the removed block without gluing words together."""
    import re as _re
    if not text:
        return text
    cleaned = _re.sub(r"<think>.*?</think>", "", text, flags=_re.DOTALL)
    cleaned = _re.sub(r"[ \t]+", " ", cleaned)
    cleaned = _re.sub(r"\n{3,}", "\n\n", cleaned).strip()
    if "<think>" in cleaned and "</think>" not in cleaned:
        cleaned = cleaned.split("<think>", 1)[0].strip()
    return cleaned


def query_openrouter(prompt):
    key = _openrouter_key()
    if not key:
        return None
    try:
        resp = requests.post(
            OPENROUTER_URL,
            headers={
                "Authorization": f"Bearer {key}",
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
        return _strip_think(text)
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


def query_groq(prompt):
    key = _groq_key()
    if not key:
        return None
    try:
        resp = requests.post(
            GROQ_URL,
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
            json={
                "model": GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 512,
            },
            timeout=15,
        )
        data = resp.json()
        text = data["choices"][0]["message"]["content"]
        _state["active_model"] = f"groq/{GROQ_MODEL}"
        _state["outputs"] += 1
        return _strip_think(text)
    except Exception as e:
        log_event("warn", f"[GROQ] Failed: {e}")
        return None


def query(prompt):
    result = query_openrouter(prompt)
    if result:
        return result
    log_event("warn", "[MODEL] OpenRouter unavailable. Falling back to Groq.")
    result = query_groq(prompt)
    if result:
        return result
    log_event("warn", "[MODEL] Groq unavailable. Falling back to Ollama.")
    result = query_ollama(prompt)
    if result:
        return result
    _state["errors"] += 1
    return "[NatHub] No model responded. Check OpenRouter/Groq keys or Ollama status."


# ─────────────────────────────────────────────────────────────────────────────
# ZEROCLAW — cron job wiring
# ─────────────────────────────────────────────────────────────────────────────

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
    print(f"{DIM}{'─'*50}{R}")
    for j in jobs:
        status = f"{CG}ON{R}" if j.get("enabled") else f"{CR}OFF{R}"
        print(f"  {status}  {B}{j['name']}{R}")
        print(f"      {DIM}{j['schedule']}  →  {j['command']}{R}")
    print()


def cron_sync_system():
    """Push ZeroClaw jobs into actual system crontab."""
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


# ─────────────────────────────────────────────────────────────────────────────
# MOLT — agent cycle engine
# ─────────────────────────────────────────────────────────────────────────────

def molt_spawn(task, model_hint=None):
    _state["agents"] += 1
    agent_id = f"molt_{int(time.time())}"
    log_event("info", f"[MOLT] Spawning agent {agent_id} → {task[:60]}")
    print(f"{CB}[Molt]{R} Agent {DIM}{agent_id}{R} spawned → {task[:60]}")

    result = query(task)

    _state["molt_cycles"] += 1
    _state["agents"] = max(0, _state["agents"] - 1)
    log_event("ok", f"[MOLT] Cycle complete. Agent {agent_id} done.")
    print(f"{CG}[Molt]{R} Cycle {_state['molt_cycles']} complete.")
    return result


# ─────────────────────────────────────────────────────────────────────────────
# aFIREFLY — scout dispatch
# ─────────────────────────────────────────────────────────────────────────────

def firefly_scout(target, simulate=False):
    # Crostini: live Firefly is firefly_lite.py in the Boardroom (vertical scout).
    # Fallback to classic scout.py if present.
    scout = FIREFLY_DIR / "firefly_lite.py"
    if not scout.exists():
        scout = FIREFLY_DIR / "scout.py"
    if not scout.exists():
        log_event("err", f"[FIREFLY] No scout found in {FIREFLY_DIR}")
        print(f"{CR}[aFirefly]{R} No firefly_lite.py or scout.py in {FIREFLY_DIR}")
        _state["errors"] += 1
        return
    if scout.name == "firefly_lite.py":
        cmd = ["python", str(scout), f"--vertical={target}"]
        if simulate:
            cmd.append("--deep")  # simulate maps to deep context pull
    else:
        cmd = ["python", str(scout), f"--target={target}"]
        if simulate:
            cmd.append("--simulate")
    log_event("info", f"[FIREFLY] Scout dispatched → {target}")
    print(f"{CM}[aFirefly]{R} Scout → {B}{target}{R}")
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


# ─────────────────────────────────────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────────────────────────────────────

def log_event(level, msg):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{ts}  [{level.upper()}]  {msg}\n"
    with open(NATHUB_LOG, "a") as f:
        f.write(line)


# ─────────────────────────────────────────────────────────────────────────────
# STATUS TICKER
# ─────────────────────────────────────────────────────────────────────────────

def status():
    elapsed = int(time.time() - _state["start"])
    h = elapsed // 3600
    m = (elapsed % 3600) // 60
    s = elapsed % 60
    runtime = f"{h:02d}:{m:02d}:{s:02d}"
    bus_line = f"{CG}ONLINE{R}" if BUS_AVAILABLE else f"{CR}OFFLINE{R}"
    try:
        bus_pending = BUS.status().get("pending", "?") if BUS_AVAILABLE else "?"
    except Exception:
        bus_pending = "?"
    print(f"""
{CT}{B}── NatHub Status ──────────────────────────────{R}
  Model       {B}{_state['active_model']}{R}
  Runtime     {B}{runtime}{R}
  Agents      {B}{_state['agents']}{R} active
  Molt cycles {B}{_state['molt_cycles']}{R}
  Outputs     {B}{_state['outputs']}{R}
  Errors      {CR if _state['errors'] else CG}{_state['errors']}{R}
  Bus         {bus_line}  ({B}{bus_pending}{R} pending)
{CT}──────────────────────────────────────────────{R}
""")# ─────────────────────────────────────────────────────────────────────────────
# ENGINE ROOM BUS COMMANDS
# ─────────────────────────────────────────────────────────────────────────────

JANE_TYPES = ("conversation", "jane_intent", "jane_request", "jane_command", "jane_prompt")


def _extract_prompt(payload: dict) -> str:
    """Pull the free-text prompt from a bus payload, any shape."""
    for key in ("prompt", "text", "command", "content", "message", "intent"):
        val = payload.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    if isinstance(payload, str) and payload.strip():
        return payload.strip()
    return ""


def handle_bus_message(msg: dict) -> None:
    """Process a single incoming bus message.

    Jane-type messages (conversation / jane_*) get routed through Jane's
    model layer: prompt → nathub.query() → reply sent back to the sender
    on the bus as a jane_reply. Everything else is logged and surfaced.
    """
    mtype = msg.get("type", "")
    sender = msg.get("sender", "unknown")
    payload = msg.get("payload", {})

    if mtype in JANE_TYPES and BUS_AVAILABLE:
        prompt = _extract_prompt(payload)
        if prompt:
            log_event("info", f"[JANE] Bus intent from {sender}: {prompt[:80]}")
            reply = query(prompt) or "[jane] Model chain unavailable."
            BUS.send(sender, {"reply": reply, "to": "jane"}, message_type="jane_reply")
            log_event("ok", f"[JANE] Reply sent → {sender}")
            print(f"{CG}[Jane]{R} ← {sender}: {prompt[:60]}…")
            print(f"{CG}[Jane]{R} → reply: {reply[:120]}")
            return

    print(f"{CG}[Bus]{R} {mtype} from {B}{sender}{R}: {json.dumps(payload)[:120]}")


def bus_cmd(parts):
    """Handle `bus` REPL command: status | send | receive | route."""
    if not BUS_AVAILABLE:
        print(f"{CR}[Bus]{R} integration_bus unavailable: {BUS_ERR}")
        return
    sub = parts[1].lower() if len(parts) > 1 else "status"

    if sub == "status":
        st = BUS.status()
        print(f"{CT}{B}── Engine Room Bus: nathub ──{R}")
        print(f"  Pending  {B}{st['pending']}{R}")
        print(f"  Total    {B}{st['total']}{R}")
        for m in st["messages"]:
            mark = f"{CG}✓{R}" if m["acknowledged"] else f"{CY}·{R}"
            print(f"  {mark} {m['type']:>14}  ← {m['sender']:>16}  pri {m['priority']}")

    elif sub == "send":
        if len(parts) < 4:
            print(f"{CY}Usage: bus send <to> <type> <json>{R}")
            return
        to = parts[2]
        mtype = parts[3]
        try:
            payload = json.loads(" ".join(parts[4:])) if len(parts) > 4 else {}
        except json.JSONDecodeError:
            print(f"{CR}Bad JSON payload.{R}")
            return
        msg_id = BUS.send(to, payload, message_type=mtype)
        log_event("ok", f"[BUS] Sent {mtype} → {to} ({msg_id[:8]})")
        print(f"{CG}[Bus]{R} Sent {B}{mtype}{R} → {to}  id={msg_id[:8]}")

    elif sub == "receive":
        msgs = BUS.receive()
        if not msgs:
            print(f"{DIM}[Bus] Inbox empty.{R}")
            return
        for msg in msgs:
            handle_bus_message(msg)
            BUS.acknowledge(msg["id"])
        log_event("ok", f"[BUS] Drained {len(msgs)} message(s).")

    elif sub == "route":
        if len(parts) < 3:
            print(f"{CY}Usage: bus route <type> <json>{R}")
            return
        mtype = parts[2]
        try:
            payload = json.loads(" ".join(parts[3:])) if len(parts) > 3 else {}
        except json.JSONDecodeError:
            print(f"{CR}Bad JSON payload.{R}")
            return
        ids = ROUTER.route(mtype, payload, sender="nathub")
        print(f"{CG}[Bus]{R} Routed {B}{mtype}{R} → {len(ids)} target(s): {[i[:8] for i in ids]}")

    else:
        print(f"{CY}Bus subcommands: status | send <to> <type> <json> | receive | route <type> <json>{R}")


# ─────────────────────────────────────────────────────────────────────────────
# INTERACTIVE SHELL
# ─────────────────────────────────────────────────────────────────────────────


def repl(dev=False):
    print(f"{CG}[NatHub]{R} Shell active. Type {B}help{R} or a natural language prompt.")
    print(f"{DIM}  Commands: help · status · scout <target> · molt <task> · cron · exit{R}\n")
    while True:
        try:
            raw = input(f"{CT}nathub{R} {DIM}›{R} ").strip()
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
            print(f"""
{CT}{B}NatHub Commands{R}
  {B}status{R}              — runtime stats
  {B}scout <target>{R}      — dispatch aFirefly scout
  {B}scout sim <target>{R}  — simulate scout (no network)
  {B}molt <task>{R}         — spawn a Molt agent cycle
  {B}cron{R}                — list ZeroClaw jobs
  {B}cron add{R}            — wire a new cron job
  {B}cron sync{R}           — push jobs to system crontab
  {B}bus{R}                 — engine room bus: status | send | receive | route
  {B}bus send <to> <json>{R}  — send message over integration bus
  {B}bus receive{R}         — drain inbox and ack
  {B}bus route <type> <json>{R} — route by capability
  {B}log{R}                 — tail nathub log
  {B}<anything else>{R}     — send to model
""")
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
        elif cmd == "bus":
            bus_cmd(parts)
        elif cmd == "log":
            if NATHUB_LOG.exists():
                lines = NATHUB_LOG.read_text().splitlines()[-30:]
                print("\n".join(lines))
            else:
                print(f"{DIM}No log yet.{R}")
        else:
            # Natural language → model
            result = query(raw)
            print(f"\n{result}\n")


# ─────────────────────────────────────────────────────────────────────────────
# ENTRY
# ─────────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        prog="nathub",
        description="NatHub — Natural Language Hub. Ground upward."
    )
    parser.add_argument("--dev", action="store_true", help="Enable C-3PO debug mode")
    parser.add_argument("--no-banner", action="store_true", help="Skip startup banner")
    parser.add_argument("--scout", metavar="TARGET", help="One-shot scout and exit")
    parser.add_argument("--molt", metavar="TASK", help="One-shot molt cycle and exit")
    parser.add_argument("--status", action="store_true", help="Print status and exit")
    parser.add_argument("--cron-list", action="store_true", help="List cron jobs and exit")
    parser.add_argument("--cron-sync", action="store_true", help="Sync cron to system")
    args = parser.parse_args()

    if not args.no_banner:
        dickbutt_walk()
        banner()

    c3po_boot(args.dev)
    log_event("info", "[NATHUB] Started.")

    # Surface pending bus messages at boot
    if BUS_AVAILABLE:
        try:
            pending = BUS.receive()
            if pending:
                print(f"{CY}[Bus]{R} {len(pending)} pending message(s) in inbox:")
                for msg in pending:
                    handle_bus_message(msg)
                    BUS.acknowledge(msg["id"])
        except Exception as bus_boot_err:
            log_event("warn", f"[BUS] Boot inbox check failed: {bus_boot_err}")

    # One-shot modes
    if args.status:
        status()
        return
    if args.cron_list:
        cron_list()
        return
    if args.cron_sync:
        cron_sync_system()
        return
    if args.scout:
        firefly_scout(args.scout)
        return
    if args.molt:
        result = molt_spawn(args.molt)
        print(result)
        return

    # Wire default ZeroClaw jobs if empty
    data = load_cron()
    if not data.get("jobs"):
        log_event("info", "[ZEROCLAW] Empty cron detected. Wiring defaults.")
        scout_path = FIREFLY_DIR / "firefly_lite.py"
        scout_cmd = f"python {scout_path} --vertical=retail" if scout_path.exists() else \
                    f"python {FIREFLY_DIR}/scout.py --target=walmart.com --simulate"
        cron_add(
            "aFirefly Heartbeat",
            scout_cmd,
            "0 */6 * * *"
        )
        cron_add(
            "NatHub Log Rotate",
            f"tail -500 {NATHUB_LOG} > {NATHUB_LOG}.tmp && mv {NATHUB_LOG}.tmp {NATHUB_LOG}",
            "0 2 * * *"
        )
        print(f"{CG}[ZeroClaw]{R} Default jobs wired. Run {B}cron sync{R} to push to system crontab.\n")

    repl(dev=args.dev)


if __name__ == "__main__":
    main()

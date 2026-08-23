# NatHub

Canonical conversational shell. The nerve system. Ground upward.

## Type: PaaS

## Status: ACTIVE — wired to the engine room bus (2026-08-23)

## Versions
- `nathub.py`      — **CANONICAL**. Full command REPL + engine room bus wiring. Use this one.
- `nathub_v2.py`   — legacy variant, model-as-interface design (kept for reference)
- `nathubtoo.py`   — legacy variant (kept for reference)

## Run it
```bash
cd ~/NatHub
python3 nathub.py                 # interactive shell
python3 nathub.py --status        # one-shot status
python3 nathub.py --scout retail  # one-shot firefly scout
python3 nathub.py --molt "task"   # one-shot molt cycle
```

## Commands (REPL)
- `status` — runtime stats + bus state
- `scout <target>` — dispatch Firefly scout (firefly_lite.py in Boardroom on Crostini)
- `molt <task>` — spawn a Molt agent cycle
- `cron` / `cron add` / `cron sync` — ZeroClaw cron wiring
- `bus status` — engine room bus inbox
- `bus send <to> <type> <json>` — send over integration bus
- `bus receive` — drain inbox + ack
- `bus route <type> <json>` — route by capability
- `<anything else>` — sent to model (Qwen via OpenRouter, Groq fallback)

## Engine Room Bus Integration
- Imports `~/RootBase/integration_bus.py`, registers as project `nathub`
- Routes registered in `MessageRouter.CAPABILITIES`: `conversation`, `nathub_request`, `nathub_command`
- Pending inbox messages are surfaced at boot
- Bus state shown in `status`

## Model layer
- Primary: Qwen via OpenRouter (`qwen/qwen3-8b`, env-overridable via `OPENROUTER_MODEL`)
- Fallback: Groq `llama-3.3-70b-versatile` (key from `~/.concierge/vault.json` or `GROQ_API_KEY`)
- Last resort: Ollama (does not work on this hardware — expected to fail)

## Paths (Crostini)
- Logs: `~/NatHub/logs/nathub.log`
- Firefly: `~/Official-Vertical-AI-Boardroom/firefly_lite.py` (env-overridable via `FIREFLY_DIR`)
- ZeroClaw cron: `~/.openclaw/cron/jobs.json`

## API Key Management
- Store keys in `~/.concierge/vault.json` (ecosystem convention) or env vars
- DO NOT COMMIT keys

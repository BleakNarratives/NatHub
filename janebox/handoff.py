"""
janebox.handoff — Context-limit handoff bundles.

When a session approaches its context budget, JaneBox writes a handoff bundle:
a JSON file capturing the session's compressed memory (summary + tail of the
conversation), open tasks, next steps, tool state, and where the full
transcript lives. A fresh session can `--resume <bundle>` and pick up exactly
where the old one left off, without re-growing the full context window.

Bundle fields:
  schema         — "janebox.handoff.v1"
  session_id     — source session
  written_at     — ISO timestamp
  reason         — why the handoff happened (context_limit | manual)
  summary        — model-written or heuristic digest of early conversation
  tail           — last N raw messages (verbatim, fits in budget)
  tasks          — open agent tasks
  next_steps     — explicit next actions for the successor session
  tool_state     — snapshot of agent-side state (cron count, agent count, …)
  transcript     — path to full JSONL transcript of the source session
  budget         — budget dict carried into the new session
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .session import BASE_DIR, Session

HANDOFFS_DIR = BASE_DIR / "handoffs"
DEFAULT_TAIL = 6  # raw messages to carry verbatim into the next session


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _heuristic_summary(history: list[dict], max_chars: int = 1200) -> str:
    """Compress early history when no model is available.

    Keeps the first exchange (intent) and the most recent assistant
    conclusions as a readable digest.
    """
    lines = []
    if history:
        first = history[0]
        who = "user" if first.get("role") == "user" else "assistant"
        lines.append(f"Session opened with {who} message: {first.get('content','')[:300]}")
    # Pull the last assistant messages as "conclusions so far"
    conclusions = [m for m in history if m.get("role") == "assistant"][-3:]
    if conclusions:
        lines.append("Progress so far:")
        for m in conclusions:
            lines.append(f"  - {m.get('content','')[:350]}")
    text = "\n".join(lines)
    return text[:max_chars]


def write_handoff(
    session: Session,
    reason: str = "context_limit",
    summary: str | None = None,
    next_steps: list[str] | None = None,
    tail: int = DEFAULT_TAIL,
    model_summarize=None,
) -> Path:
    """Write a handoff bundle for a session. Returns bundle path.

    model_summarize: optional callable(history) -> summary string. If None,
    falls back to the heuristic digest (no model dependency).
    """
    HANDOFFS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bundle_path = HANDOFFS_DIR / f"{session.session_id}_{ts}_handoff.json"

    history = session.history

    # Summary: model first, heuristic fallback
    if summary is None:
        if model_summarize is not None and history:
            try:
                summary = model_summarize(history) or _heuristic_summary(history)
            except Exception:
                summary = _heuristic_summary(history)
        else:
            summary = _heuristic_summary(history)

    # Tail: last N messages verbatim (drop nothing older — it's in the summary)
    tail_msgs = history[-tail:] if tail > 0 else []

    bundle = {
        "schema": "janebox.handoff.v1",
        "session_id": session.session_id,
        "label": session.state.get("label", ""),
        "parent_id": session.state.get("parent_id", ""),
        "written_at": _now(),
        "reason": reason,
        "summary": summary,
        "tail": tail_msgs,
        "tasks": session.open_tasks(),
        "next_steps": next_steps or session.next_steps,
        "tool_state": {
            "tokens_used": session.tokens_used,
            "turns": len(history) // 2,
            "cron_jobs": _count_cron_jobs(),
            "agent_state": _agent_state(),
        },
        "transcript": str(session.transcript_path),
        "budget": {
            "budget": session.budget,
            "used": session.tokens_used,
            "pct": round(session.tokens_used / session.budget, 4) if session.budget else 1.0,
        },
    }
    bundle_path.write_text(json.dumps(bundle, indent=2))

    # Stash a copy in the session's own handoff dir too
    session.handoff_dir.mkdir(parents=True, exist_ok=True)
    local_copy = session.handoff_dir / bundle_path.name
    local_copy.write_text(json.dumps(bundle, indent=2))

    return bundle_path


def load_handoff(bundle_path: str | Path) -> dict:
    """Load and validate a handoff bundle."""
    p = Path(bundle_path)
    if not p.exists():
        raise FileNotFoundError(f"Handoff bundle not found: {p}")
    bundle = json.loads(p.read_text())
    if bundle.get("schema") != "janebox.handoff.v1":
        raise ValueError(f"Not a janebox handoff bundle: {bundle.get('schema')}")
    return bundle


def resume_session(bundle_path: str | Path, system_prompt: str = "", budget: int = 12_000) -> Session:
    """Create a new session seeded from a handoff bundle.

    The new session's history = [seeded summary as a user/system note] + tail.
    This keeps continuity without re-growing the full prior window.
    """
    bundle = load_handoff(bundle_path)
    label = f"resume:{bundle.get('label') or bundle.get('session_id')}"

    s = Session.create(
        label=label,
        parent_id=bundle.get("session_id", ""),
        parent_bundle=str(Path(bundle_path).name),
        system_prompt=system_prompt,
        budget=budget,
    )

    # Seed: summary + open tasks as a synthetic context note
    seed_parts = [f"[HANDOFF RESUME — from session {bundle.get('session_id')}]"]
    seed_parts.append(bundle.get("summary", ""))
    if bundle.get("tasks"):
        seed_parts.append("OPEN TASKS: " + "; ".join(t["task"] for t in bundle["tasks"]))
    if bundle.get("next_steps"):
        seed_parts.append("NEXT STEPS: " + "; ".join(bundle["next_steps"]))
    seed = "\n".join(seed_parts)
    s.add_turn("user", seed)

    # Carry the verbatim tail
    for m in bundle.get("tail", []):
        s.add_turn(m.get("role", "user"), m.get("content", ""))

    # Re-hydrate tasks from the bundle
    for t in bundle.get("tasks", []):
        s.add_task(t.get("task", ""))

    # Re-hydrate next steps (not just embed them in the seed message)
    for step in bundle.get("next_steps", []):
        if step not in s.next_steps:
            s.next_steps.append(step)

    s.state["parent_bundle"] = str(Path(bundle_path).name)
    s.save()
    return s


def list_handoffs(limit: int = 10) -> list[dict]:
    """Recent handoff bundles, newest first."""
    if not HANDOFFS_DIR.exists():
        return []
    out = []
    for f in sorted(HANDOFFS_DIR.glob("*_handoff.json"), reverse=True):
        try:
            b = json.loads(f.read_text())
        except Exception:
            continue
        out.append({
            "path": str(f),
            "name": f.name,
            "session_id": b.get("session_id"),
            "written_at": b.get("written_at"),
            "reason": b.get("reason"),
            "tasks": len(b.get("tasks", [])),
            "turns": b.get("tool_state", {}).get("turns", 0),
        })
        if len(out) >= limit:
            break
    return out


# ── Tool-state snapshot helpers (best-effort, never fatal) ──────────────────

def _count_cron_jobs() -> int:
    try:
        import nathub  # noqa: F401
        return len(nathub.load_cron().get("jobs", []))
    except Exception:
        return -1


def _agent_state() -> dict:
    try:
        import nathub  # noqa: F401
        return {"agents": nathub._state.get("agents", 0),
                "molt_cycles": nathub._state.get("molt_cycles", 0),
                "outputs": nathub._state.get("outputs", 0),
                "errors": nathub._state.get("errors", 0)}
    except Exception:
        return {}

"""
janebox.session — Session state, transcript, and handoff registry.

A JaneBox session is a directory under ~/NatHub/logs/janebox/sessions/<id>/
containing:
  state.json       — session metadata, history, budget, tasks, parent links
  transcript.jsonl — append-only full transcript (every raw turn)
  handoffs/        — handoff bundles written for this session

Resuming a handoff creates a NEW session whose state.json carries the
parent_id and a seeded history (summary + tail), so continuity survives
context rollover without re-growing the full window.
"""
from __future__ import annotations

import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE_DIR = Path.home() / "NatHub" / "logs" / "janebox"
SESSIONS_DIR = BASE_DIR / "sessions"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)[:48] or "session"


def session_dir(session_id: str) -> Path:
    return SESSIONS_DIR / _safe(session_id)


def ensure_dirs() -> None:
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    (BASE_DIR / "handoffs").mkdir(parents=True, exist_ok=True)


class Session:
    """A JaneBox session with persisted state and transcript."""

    def __init__(self, session_id: str, state: dict):
        self.session_id = session_id
        self.state = state
        self.dir = session_dir(session_id)
        self.state_path = self.dir / "state.json"
        self.transcript_path = self.dir / "transcript.jsonl"
        self.handoff_dir = self.dir / "handoffs"
        self.history: list[dict] = state.get("history", [])
        self.tasks: list[dict] = state.get("tasks", [])
        self.next_steps: list[str] = state.get("next_steps", [])
        self.budget = state.get("budget", 12_000)
        self.tokens_used = state.get("tokens_used", 0)
        self.system_prompt = state.get("system_prompt", "")

    # ── Constructors ────────────────────────────────────────────────────────

    @classmethod
    def create(
        cls,
        label: str = "",
        parent_id: str = "",
        parent_bundle: str = "",
        system_prompt: str = "",
        budget: int = 12_000,
    ) -> "Session":
        ensure_dirs()
        sid = new_id()
        state = {
            "session_id": sid,
            "label": label,
            "created": now_iso(),
            "updated": now_iso(),
            "parent_id": parent_id,
            "parent_bundle": parent_bundle,
            "system_prompt": system_prompt,
            "budget": budget,
            "tokens_used": 0,
            "history": [],
            "tasks": [],
            "next_steps": [],
            "status": "active",
            "ended": None,
        }
        s = cls(sid, state)
        s.dir.mkdir(parents=True, exist_ok=True)
        s.handoff_dir.mkdir(parents=True, exist_ok=True)
        s.save()
        return s

    @classmethod
    def load(cls, session_id: str) -> "Session":
        sp = session_dir(session_id) / "state.json"
        if not sp.exists():
            raise FileNotFoundError(f"No session {session_id} at {sp}")
        return cls(session_id, json.loads(sp.read_text()))

    # ── Persistence ─────────────────────────────────────────────────────────

    def save(self) -> None:
        self.state["updated"] = now_iso()
        self.state["history"] = self.history
        self.state["tasks"] = self.tasks
        self.state["next_steps"] = self.next_steps
        self.state["tokens_used"] = self.tokens_used
        self.state["budget"] = self.budget
        self.state["system_prompt"] = self.system_prompt
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2))

    def append_transcript(self, role: str, content: str, meta: dict | None = None) -> None:
        """Append one raw turn to the JSONL transcript (never truncated)."""
        rec = {
            "ts": now_iso(),
            "role": role,
            "content": content,
            "meta": meta or {},
        }
        with self.transcript_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")

    # ── Budget / history ────────────────────────────────────────────────────

    def add_turn(self, role: str, content: str) -> None:
        """Add a message to history AND the transcript; bump token count."""
        self.history.append({"role": role, "content": content})
        self.tokens_used += self._estimate(content)
        self.append_transcript(role, content)
        self.save()

    def _estimate(self, text: str) -> int:
        return max(1, int(len(text) / 4)) + 8

    @property
    def context_pct(self) -> float:
        return self.tokens_used / self.budget if self.budget else 1.0

    # ── Tasks (agent-side checklist) ────────────────────────────────────────

    def add_task(self, task: str) -> dict:
        t = {"id": new_id()[:6], "task": task, "status": "open", "created": now_iso()}
        self.tasks.append(t)
        self.save()
        return t

    def complete_task(self, task_id: str) -> bool:
        for t in self.tasks:
            if t["id"] == task_id:
                t["status"] = "done"
                t["completed"] = now_iso()
                self.save()
                return True
        return False

    def open_tasks(self) -> list[dict]:
        return [t for t in self.tasks if t["status"] == "open"]

    # ── Lifecycle ───────────────────────────────────────────────────────────

    def close(self, reason: str = "ended") -> None:
        # Idempotent: never overwrite a more meaningful end reason
        # (e.g. context_limit_handoff) with a generic later one.
        if self.state.get("status") == "closed" and self.state.get("end_reason"):
            return
        self.state["status"] = "closed"
        self.state["ended"] = now_iso()
        self.state["end_reason"] = reason
        self.save()

    def resume_info(self) -> str:
        parent = self.state.get("parent_id")
        src = self.state.get("parent_bundle", "")
        line = f"  session     {self.session_id}  ({self.state.get('label', '')})"
        if parent:
            line += f"\n  parent      {parent}"
            if src:
                line += f"\n  resumed from {src}"
        return line


def list_sessions(limit: int = 15) -> list[dict]:
    """Return recent sessions (newest first) as lightweight dicts."""
    ensure_dirs()
    out = []
    for d in sorted(SESSIONS_DIR.iterdir(), reverse=True):
        sp = d / "state.json"
        if not sp.exists():
            continue
        try:
            st = json.loads(sp.read_text())
        except Exception:
            continue
        out.append({
            "session_id": st.get("session_id"),
            "label": st.get("label", ""),
            "created": st.get("created", ""),
            "status": st.get("status", "?"),
            "turns": len(st.get("history", [])) // 2,
            "tokens": st.get("tokens_used", 0),
            "budget": st.get("budget", 0),
            "pct": round(st.get("tokens_used", 0) / st.get("budget", 1), 3),
            "parent_id": st.get("parent_id", ""),
        })
        if len(out) >= limit:
            break
    return out

#!/usr/bin/env python3
"""
jane_box.py — JaneBox Agent Autonomy Shell

Wraps Jane (NatHub intent router) with session persistence, a context
budget, and clean handoff at context limits.

USAGE:
    python3 jane_box.py --new "label"          Start a fresh session
    python3 jane_box.py --resume <bundle.json> Resume from a handoff bundle
    python3 jane_box.py --status               List sessions + handoffs
    python3 jane_box.py --handoff <session_id> Force a handoff for a session
    python3 jane_box.py --show <session_id>    Show session state + history

REPL COMMANDS:
    /status          — session, budget usage, open tasks
    /tasks           — list open tasks
    /task add <text> — add a task to the checklist
    /task done <id>  — mark a task complete
    /next <steps>    — record next steps for the handoff
    /handoff         — write a handoff bundle now
    /exit            — close session cleanly

Auto-handoff: when the context budget crosses the hard threshold (95%),
JaneBox writes a handoff bundle, prints the resume command, and exits
cleanly — no context cliff, no lost state.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# Make nathub importable (sibling module)
_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE))

from janebox.context import ContextBudget, DEFAULT_BUDGET, from_state
from janebox.handoff import (
    write_handoff,
    resume_session,
    list_handoffs,
)
from janebox.session import (
    Session,
    list_sessions,
    ensure_dirs,
)

# ── Model layer (delegates to nathub's fallback chain) ──────────────────────

def _call_model(history: list[dict]) -> str:
    """Build a transcript-style prompt and call nathub.query().

    nathub.query() runs OpenRouter → Groq → Ollama fallback, so JaneBox
    gets the same model chain as the canonical shell.
    """
    import nathub
    lines = []
    for m in history:
        role = "User" if m["role"] == "user" else "Jane"
        lines.append(f"{role}: {m['content']}")
    lines.append("Jane:")
    prompt = "\n".join(lines)
    result = nathub.query(prompt)
    return (result or "").strip()


# ── REPL ────────────────────────────────────────────────────────────────────

BANNER = """\
JaneBox — Jane with a memory and a budget.
Some people never learn. JaneBox remembers what they learned anyway.
"""


def _print_budget(session: Session) -> str:
    pct = session.context_pct
    return (f"  context: {session.tokens_used}/{session.budget} tokens "
            f"({pct:.0%})")


def _handle_command(session: Session, cmd: str) -> bool:
    """Handle a /command. Returns False if the REPL should exit."""
    parts = cmd.split(maxsplit=1)
    verb = parts[0]
    arg = parts[1].strip() if len(parts) > 1 else ""

    if verb == "/status":
        print(session.resume_info())
        print(_print_budget(session))
        print(f"  tasks open: {len(session.open_tasks())}")
        print(f"  next steps: {len(session.next_steps)}")
        return True

    if verb == "/tasks":
        tasks = session.open_tasks()
        if not tasks:
            print("  no open tasks")
        for t in tasks:
            print(f"  [{t['id']}] {t['task']}")
        return True

    if verb == "/task" and arg.startswith("add "):
        t = session.add_task(arg[4:])
        print(f"  task added [{t['id']}]: {t['task']}")
        return True

    if verb == "/task" and arg.startswith("done "):
        tid = arg[5:]
        if session.complete_task(tid):
            print(f"  task {tid} done")
        else:
            print(f"  no open task {tid}")
        return True

    if verb == "/next":
        if arg:
            session.next_steps = [s for s in session.next_steps if s != arg]
            session.next_steps.append(arg)
            session.save()
            print(f"  next step recorded: {arg}")
        else:
            for i, s in enumerate(session.next_steps, 1):
                print(f"  {i}. {s}")
        return True

    if verb == "/handoff":
        bundle = write_handoff(session, reason="manual")
        print(f"  handoff written: {bundle}")
        print(f"  resume with: python3 {Path(__file__).name} --resume {bundle}")
        return True

    if verb == "/exit":
        return False

    print(f"  unknown command: {verb} (try /status /tasks /next /handoff /exit)")
    return True


def repl(session: Session, budget: ContextBudget) -> None:
    print(f"session {session.session_id} — {session.state.get('label', '')}")
    print(_print_budget(session))
    print()
    while True:
        try:
            raw = input("JaneBox› ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\n  closing session...")
            break

        if not raw:
            continue

        # Commands never count against context
        if raw.startswith("/"):
            if not _handle_command(session, raw):
                break
            continue

        # Natural language turn — counts against the budget
        budget.add("user", raw)
        session.add_turn("user", raw)

        print("  ...thinking")
        response = _call_model(session.history)
        if not response:
            response = "[model chain unavailable — OpenRouter/Groq/Ollama all down]"
        budget.add("assistant", response)
        session.add_turn("assistant", response)
        print(f"\n  {response}\n")
        print(_print_budget(session))

        # Auto-handoff at the hard threshold
        if budget.is_hard():
            print("\n  ⚠ CONTEXT LIMIT — writing handoff bundle")
            bundle = write_handoff(session, reason="context_limit")
            print(f"  handoff: {bundle}")
            print(f"  resume:  python3 {Path(__file__).name} --resume {bundle}")
            session.close(reason="context_limit_handoff")
            break

        # Nudge at the soft threshold
        if budget.is_soft():
            print("  ⚠ context at {:.0%} — consider /handoff before you hit the wall".format(
                budget.pct))


# ── CLI ─────────────────────────────────────────────────────────────────────

def cmd_status() -> None:
    print("=== JaneBox sessions ===")
    sessions = list_sessions()
    if not sessions:
        print("  (none)")
    for s in sessions:
        pct = s.get("pct", 0)
        flag = "⚠" if pct > 0.8 else " "
        print(f"  {flag} {s['session_id']}  {s['label'] or '(no label)'}  "
              f"{s['status']}  {s['turns']} turns  {s['tokens']}/{s['budget']} "
              f"({pct:.0%})"
              + (f"  ← parent {s['parent_id']}" if s.get("parent_id") else ""))

    print("\n=== JaneBox handoffs ===")
    handoffs = list_handoffs()
    if not handoffs:
        print("  (none)")
    for h in handoffs:
        print(f"  {h['name']}  [{h['reason']}]  {h['session_id']}  "
              f"{h['turns']} turns  {h['tasks']} open tasks")


def cmd_show(session_id: str) -> None:
    try:
        s = Session.load(session_id)
    except FileNotFoundError as e:
        print(f"error: {e}")
        sys.exit(1)
    print(s.resume_info())
    print(_print_budget(s))
    print(f"\nlabel:      {s.state.get('label', '')}")
    print(f"status:     {s.state.get('status')}")
    print(f"created:    {s.state.get('created')}")
    print(f"next steps: {json.dumps(s.next_steps, indent=2)}")
    print(f"\nhistory ({len(s.history)} messages):")
    for m in s.history:
        who = "U" if m["role"] == "user" else "J"
        print(f"  [{who}] {m['content'][:140]}")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="jane_box",
        description="JaneBox — Jane with session memory and context handoff.",
    )
    parser.add_argument("--new", metavar="LABEL", help="start a fresh session")
    parser.add_argument("--resume", metavar="BUNDLE", help="resume from a handoff bundle")
    parser.add_argument("--status", action="store_true", help="list sessions and handoffs")
    parser.add_argument("--show", metavar="SESSION_ID", help="show a session's state")
    parser.add_argument("--handoff", metavar="SESSION_ID", help="force a handoff for a session")
    parser.add_argument("--budget", type=int, default=DEFAULT_BUDGET,
                        help=f"context budget in tokens (default {DEFAULT_BUDGET})")
    args = parser.parse_args()

    ensure_dirs()

    if args.status:
        cmd_status()
        return

    if args.show:
        cmd_show(args.show)
        return

    if args.handoff:
        try:
            s = Session.load(args.handoff)
        except FileNotFoundError as e:
            print(f"error: {e}")
            sys.exit(1)
        bundle = write_handoff(s, reason="manual")
        print(f"handoff written: {bundle}")
        print(f"resume with: python3 {Path(__file__).name} --resume {bundle}")
        return

    # New or resumed session
    if args.resume:
        s = resume_session(args.resume, budget=args.budget)
        print(BANNER)
        print(f"resumed session {s.session_id} from {args.resume}")
        print(f"parent: {s.state.get('parent_id')}")
        print(_print_budget(s))
        print()
    else:
        s = Session.create(label=args.new or "", budget=args.budget)
        print(BANNER)
        print(f"new session {s.session_id}" + (f" — {args.new}" if args.new else ""))

    budget = from_state(s.state)
    repl(s, budget)
    s.close(reason="repl_exit")


if __name__ == "__main__":
    main()

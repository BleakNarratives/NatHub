"""
janebox.context — Token estimation and context budget tracking.

JaneBox sessions carry a running estimate of context usage so they can
hand off to a fresh session BEFORE the model's context window is exhausted.
Estimation is a cheap heuristic (chars/4 ≈ tokens, plus per-message overhead);
it errs on the side of early handoff, which is the safe direction.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# Rough per-message overhead (role markers, framing)
MSG_OVERHEAD = 8
# Heuristic: ~4 chars per token for mixed prose/code
CHARS_PER_TOKEN = 4.0

# Default budget: conservative (safe handoff well before real limits)
DEFAULT_BUDGET = 12_000
SOFT_THRESHOLD = 0.80   # warn + suggest handoff
HARD_THRESHOLD = 0.95   # auto-handoff


def estimate_tokens(text: str) -> int:
    """Estimate token count for a string (chars/4 heuristic)."""
    if not text:
        return 0
    return max(1, int(len(text) / CHARS_PER_TOKEN))


def estimate_message_tokens(role: str, content: str) -> int:
    """Estimate tokens for a single chat message."""
    return estimate_tokens(content) + MSG_OVERHEAD


@dataclass
class ContextBudget:
    """Tracks cumulative estimated context usage for a session."""

    budget: int = DEFAULT_BUDGET
    soft: float = SOFT_THRESHOLD
    hard: float = HARD_THRESHOLD
    used: int = 0
    system_prompt: str = ""

    def __post_init__(self):
        if self.system_prompt:
            self.used = estimate_tokens(self.system_prompt)

    @property
    def pct(self) -> float:
        return self.used / self.budget if self.budget else 1.0

    def add(self, role: str, content: str) -> int:
        """Account for a message; returns tokens added."""
        n = estimate_message_tokens(role, content)
        self.used += n
        return n

    def is_soft(self) -> bool:
        return self.pct >= self.soft

    def is_hard(self) -> bool:
        return self.pct >= self.hard

    def remaining(self) -> int:
        return max(0, self.budget - self.used)

    def snapshot(self) -> dict:
        return {
            "budget": self.budget,
            "used": self.used,
            "pct": round(self.pct, 4),
            "remaining": self.remaining(),
            "soft": self.soft,
            "hard": self.hard,
        }


def from_state(state: dict) -> ContextBudget:
    """Rebuild a budget from a persisted session state."""
    b = ContextBudget(
        budget=state.get("budget", DEFAULT_BUDGET),
        soft=state.get("soft_threshold", SOFT_THRESHOLD),
        hard=state.get("hard_threshold", HARD_THRESHOLD),
        used=state.get("tokens_used", 0),
        system_prompt=state.get("system_prompt", ""),
    )
    return b


def to_state(budget: ContextBudget) -> dict:
    """Serialize a budget into session state dict."""
    return {
        "budget": budget.budget,
        "tokens_used": budget.used,
        "soft_threshold": budget.soft,
        "hard_threshold": budget.hard,
    }

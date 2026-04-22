"""
Evolver Capsule Schema
======================
Schema for Evolver → MemOS capsule/evolution event files
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class EvolutionKind(str, Enum):
    """Evolution event kinds (lifecycle stages)"""
    SIGNAL = "signal"
    HYPOTHESIS = "hypothesis"
    ATTEMPT = "attempt"
    OUTCOME = "outcome"


class MutationCategory(str, Enum):
    """Mutation intent categories"""
    REPAIR = "repair"
    OPTIMIZE = "optimize"
    INNOVATE = "innovate"
    EXPLORE = "explore"


class OutcomeStatus(str, Enum):
    """Outcome status values"""
    SUCCESS = "success"
    FAILURE = "failure"
    PARTIAL = "partial"


class GeneRef(BaseModel):
    """Reference to a Gene asset"""
    id: Optional[str] = None
    asset_id: Optional[str] = None


class Mutation(BaseModel):
    """Mutation metadata"""
    id: Optional[str] = None
    category: MutationCategory = MutationCategory.REPAIR
    trigger_signals: list[str] = Field(default_factory=list)
    target: Optional[str] = None
    expected_effect: Optional[str] = None
    risk_level: Optional[str] = None


class Hypothesis(BaseModel):
    """Hypothesis for evolution"""
    id: Optional[str] = None
    text: Optional[str] = None
    predicted_outcome: Optional[dict[str, Any]] = None


class Action(BaseModel):
    """Action taken"""
    id: Optional[str] = None
    drift: Optional[bool] = None
    selected_by: Optional[str] = None
    selector: Optional[dict[str, Any]] = None


class Outcome(BaseModel):
    """Outcome result"""
    status: OutcomeStatus
    score: float = Field(ge=0.0, le=1.0)
    duration_ms: Optional[int] = None
    note: Optional[str] = None
    observed: Optional[dict[str, Any]] = None
    predictive: Optional[dict[str, Any]] = None


class Confidence(BaseModel):
    """Confidence metrics"""
    half_life_days: int = 30
    gdi_score: Optional[float] = None


class Personality(BaseModel):
    """Personality state"""
    key: Optional[str] = None
    state: Optional[dict[str, Any]] = None


class CapsulesUsed(BaseModel):
    """Capsules used in this event"""
    used: list[str] = Field(default_factory=list)


class ObservedEvidence(BaseModel):
    """Evidence in observed state"""
    recent_session_tail: Optional[str] = None
    today_log_tail: Optional[str] = None


class ObservedState(BaseModel):
    """Observed system state when event was created"""
    agent: Optional[str] = None
    session_scope: Optional[str] = None
    drift_enabled: Optional[bool] = None
    review_mode: Optional[bool] = None
    dry_run: Optional[bool] = None
    system_health: Optional[str] = None
    mood: Optional[str] = None
    scan_ms: Optional[int] = None
    memory_size_bytes: Optional[int] = None
    recent_error_count: Optional[int] = None
    node: Optional[str] = None
    platform: Optional[str] = None
    cwd: Optional[str] = None
    evidence: Optional[ObservedEvidence] = None


class BaselineState(BaseModel):
    """Baseline state for comparison"""
    agent: Optional[str] = None
    session_scope: Optional[str] = None
    drift_enabled: Optional[bool] = None
    review_mode: Optional[bool] = None
    dry_run: Optional[bool] = None
    system_health: Optional[str] = None
    mood: Optional[str] = None
    scan_ms: Optional[int] = None
    memory_size_bytes: Optional[int] = None
    recent_error_count: Optional[int] = None
    node: Optional[str] = None
    platform: Optional[str] = None
    cwd: Optional[str] = None


class EvolutionEvent(BaseModel):
    """
    EvolutionEvent from Evolver's memory_graph.jsonl
    
    Represents a complete evolution lifecycle event
    """
    type: str = "MemoryGraphEvent"
    kind: EvolutionKind
    id: str
    ts: str
    signal: Optional[dict[str, Any]] = None  # Flexible to handle varied signal structure
    hypothesis: Optional[Hypothesis] = None
    mutation: Optional[Mutation] = None
    outcome: Optional[Outcome] = None
    gene: Optional[GeneRef] = None
    confidence: Optional[Confidence] = None
    observed: Optional[ObservedState] = None
    personality: Optional[Personality] = None
    action: Optional[Action] = None
    capsules: Optional[CapsulesUsed] = None
    baseline: Optional[BaselineState] = None
    
    @classmethod
    def from_jsonl(cls, line: str) -> EvolutionEvent:
        """Deserialize from JSONL format"""
        import json
        data = json.loads(line)
        return cls.model_validate(data)
    
    def is_successful(self) -> bool:
        """Check if this event represents a successful evolution"""
        return (
            self.outcome is not None and
            self.outcome.status == OutcomeStatus.SUCCESS
        )
    
    def get_signals(self) -> list[str]:
        """Get all signals from this event"""
        if self.signal and isinstance(self.signal, dict):
            return self.signal.get("signals", [])
        return []
    
    def get_signal_key(self) -> Optional[str]:
        """Get the signal key (e.g., 'memory_missing|user_missing')"""
        if self.signal and isinstance(self.signal, dict):
            return self.signal.get("key")
        return None
    
    def get_mutation_category(self) -> Optional[str]:
        """Get the mutation category"""
        if self.mutation:
            return self.mutation.category.value if hasattr(self.mutation.category, 'value') else str(self.mutation.category)
        return None
    
    def get_summary(self) -> str:
        """Generate a human-readable summary"""
        parts = [f"[{self.kind.value.upper()}]"]
        
        signals = self.get_signals()
        if signals:
            parts.append(f"Signals: {', '.join(signals)}")
        
        mutation_cat = self.get_mutation_category()
        if mutation_cat:
            parts.append(f"Mutation: {mutation_cat}")
        
        if self.outcome:
            parts.append(f"Outcome: {self.outcome.status.value if hasattr(self.outcome.status, 'value') else self.outcome.status} (score: {self.outcome.score})")
        
        return " | ".join(parts)


class MemOSTaskTemplate(BaseModel):
    """
    Template for creating a MemOS Task from an EvolutionEvent
    """
    task_id: str
    summary: str
    description: str
    tags: list[str]
    created_at: str
    source_event_id: str
    evo_signals: list[str]
    mutation_category: Optional[str] = None
    outcome_status: Optional[str] = None
    confidence_score: Optional[float] = None
    
    def to_markdown(self) -> str:
        """Convert to MemOS Task format"""
        lines = [
            f"# {self.summary}",
            "",
            f"**Task ID:** {self.task_id}",
            f"**Created:** {self.created_at}",
            f"**Source Event:** `{self.source_event_id}`",
            "",
            "## Description",
            self.description,
            "",
            "## Tags",
            ", ".join(f"`{tag}`" for tag in self.tags),
            "",
            "## Evolution Metadata",
            f"- Signals: {', '.join(self.evo_signals)}",
            f"- Category: {self.mutation_category or 'N/A'}",
            f"- Outcome: {self.outcome_status or 'N/A'}",
            f"- Confidence: {self.confidence_score or 'N/A'}",
        ]
        return "\n".join(lines)


def event_to_task(event: EvolutionEvent) -> MemOSTaskTemplate:
    """
    Convert an EvolutionEvent to a MemOS Task template
    """
    now = datetime.now(timezone.utc).isoformat()
    
    # Extract signals (signal is now a dict)
    signals = event.get_signals()
    mutation_cat = event.get_mutation_category()
    
    # Build description
    desc_parts = []
    if signals:
        desc_parts.append(f"Detected signals: {', '.join(signals)}")
    if event.mutation:
        mutation_val = mutation_cat
        desc_parts.append(f"Mutation category: {mutation_val}")
        if event.mutation.trigger_signals:
            desc_parts.append(f"Triggered by: {', '.join(event.mutation.trigger_signals)}")
    if event.outcome:
        outcome_status = event.outcome.status.value if hasattr(event.outcome.status, 'value') else str(event.outcome.status)
        desc_parts.append(f"Outcome: {outcome_status} (score: {event.outcome.score})")
    
    # Build tags
    tags = ["evolver", "evolution"]
    if signals:
        tags.extend(signals[:3])  # Limit to 3
    if mutation_cat:
        tags.append(mutation_cat)
    if event.outcome and event.outcome.status == OutcomeStatus.SUCCESS:
        tags.append("verified")
    
    return MemOSTaskTemplate(
        task_id=f"evo_{event.id[:16]}",
        summary=f"Evolver {event.kind.value}: {signals[0] if signals else 'unknown'}",
        description="\n".join(desc_parts) or "Evolver evolution event",
        tags=tags,
        created_at=now,
        source_event_id=event.id,
        evo_signals=signals,
        mutation_category=mutation_cat,
        outcome_status=event.outcome.status.value if event.outcome and hasattr(event.outcome.status, 'value') else None,
        confidence_score=event.outcome.score if event.outcome else None,
    )

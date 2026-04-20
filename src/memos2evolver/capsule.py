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
    category: MutationCategory
    trigger_signals: list[str] = Field(default_factory=list)


class Outcome(BaseModel):
    """Outcome result"""
    status: OutcomeStatus
    score: float = Field(ge=0.0, le=1.0)
    duration_ms: Optional[int] = None


class Confidence(BaseModel):
    """Confidence metrics"""
    half_life_days: int = 30
    gdi_score: Optional[float] = None


class EvolutionSignal(BaseModel):
    """Signal extracted from memory"""
    key: Optional[str] = None
    signals: list[str] = Field(default_factory=list)
    error_signature: Optional[str] = None


class SystemHealth(BaseModel):
    """System health snapshot"""
    uptime_hours: Optional[float] = None
    node_version: Optional[str] = None
    agent_rss_mb: Optional[float] = None
    disk_percent: Optional[float] = None
    disk_free_gb: Optional[float] = None
    node_processes: Optional[int] = None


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


class EvolutionEvent(BaseModel):
    """
    EvolutionEvent from Evolver's memory_graph.jsonl
    
    Represents a complete evolution lifecycle event
    """
    type: str = "MemoryGraphEvent"
    kind: EvolutionKind
    id: str
    ts: str
    signal: Optional[EvolutionSignal] = None
    mutation: Optional[Mutation] = None
    outcome: Optional[Outcome] = None
    gene: Optional[GeneRef] = None
    confidence: Optional[Confidence] = None
    observed: Optional[ObservedState] = None
    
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
        if self.signal:
            return self.signal.signals
        return []
    
    def get_summary(self) -> str:
        """Generate a human-readable summary"""
        parts = [f"[{self.kind.value.upper()}]"]
        
        if self.signal and self.signal.signals:
            parts.append(f"Signals: {', '.join(self.signal.signals)}")
        
        if self.mutation:
            parts.append(f"Mutation: {self.mutation.category.value}")
        
        if self.outcome:
            parts.append(f"Outcome: {self.outcome.status.value} (score: {self.outcome.score})")
        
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
    
    # Build description
    desc_parts = []
    if event.signal and event.signal.signals:
        desc_parts.append(f"Detected signals: {', '.join(event.signal.signals)}")
    if event.mutation:
        desc_parts.append(f"Mutation category: {event.mutation.category.value}")
        if event.mutation.trigger_signals:
            desc_parts.append(f"Triggered by: {', '.join(event.mutation.trigger_signals)}")
    if event.outcome:
        desc_parts.append(f"Outcome: {event.outcome.status.value} (score: {event.outcome.score})")
    
    # Build tags
    tags = ["evolver", "evolution"]
    if event.signal and event.signal.signals:
        tags.extend(event.signal.signals[:3])  # Limit to 3
    if event.mutation:
        tags.append(event.mutation.category.value)
    if event.outcome and event.outcome.status == OutcomeStatus.SUCCESS:
        tags.append("verified")
    
    return MemOSTaskTemplate(
        task_id=f"evo_{event.id[:16]}",
        summary=f"Evolver {event.kind.value}: {event.signal.signals[0] if event.signal and event.signal.signals else 'unknown'}",
        description="\n".join(desc_parts) or "Evolver evolution event",
        tags=tags,
        created_at=now,
        source_event_id=event.id,
        evo_signals=event.signal.signals if event.signal else [],
        mutation_category=event.mutation.category.value if event.mutation else None,
        outcome_status=event.outcome.status.value if event.outcome else None,
        confidence_score=event.outcome.score if event.outcome else None,
    )

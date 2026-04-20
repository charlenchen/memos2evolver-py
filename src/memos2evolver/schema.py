"""
MemOS Signal Schema
===================
Schema for MemOS → Evolver signal files (JSONL format)
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field


class SignalType(str, Enum):
    """Evolver signal types"""
    LOG_ERROR = "log_error"
    RECURRING_ERROR = "recurring_error"
    UNSTABLE = "unstable"
    PERF_BOTTLENECK = "perf_bottleneck"
    TIMEOUT = "timeout"
    USER_FEATURE_REQUEST = "user_feature_request"
    USER_IMPROVEMENT_SUGGESTION = "user_improvement_suggestion"
    CAPABILITY_GAP = "capability_gap"
    STABLE_SUCCESS_PLATEAU = "stable_success_plateau"
    EXTERNAL_OPPORTUNITY = "external_opportunity"
    EVOLUTION_STAGNATION = "evolution_stagnation_detected"
    REPAIR_LOOP = "repair_loop_detected"
    TOOL_BYPASS = "tool_bypass"
    EMPTY_CYCLE_LOOP = "empty_cycle_loop_detected"
    EXPLORE_OPPORTUNITY = "explore_opportunity"


class TriggerPattern(BaseModel):
    """Pattern configuration for signal derivation"""
    keywords: list[str]
    evo_signal: SignalType


# Default trigger patterns for keyword → signal mapping
DEFAULT_TRIGGERS: dict[str, TriggerPattern] = {
    "repair": TriggerPattern(
        keywords=["error", "TypeError", "ReferenceError", "exception", "failed", "unstable", "bug", "crash"],
        evo_signal=SignalType.LOG_ERROR,
    ),
    "perf": TriggerPattern(
        keywords=["timeout", "slow", "performance", "bottleneck", "memory leak", "lag", "延迟"],
        evo_signal=SignalType.PERF_BOTTLENECK,
    ),
    "feature": TriggerPattern(
        keywords=["add", "implement", "create", "build", "feature", "想要", "需要"],
        evo_signal=SignalType.USER_FEATURE_REQUEST,
    ),
    "improve": TriggerPattern(
        keywords=["improve", "enhance", "refactor", "optimize", "优化", "better"],
        evo_signal=SignalType.USER_IMPROVEMENT_SUGGESTION,
    ),
}


class MemOSSignalHit(BaseModel):
    """A single search result from MemOS"""
    id: str
    original_excerpt: str
    relevance_score: float = Field(ge=0.0, le=1.0)
    created_at: str
    tags: list[str] = Field(default_factory=list)


class MemOSSignalQuery(BaseModel):
    """Query that triggered this signal"""
    text: str


class MemOSSignalResults(BaseModel):
    """Search results from MemOS"""
    count: int
    hits: list[MemOSSignalHit]


class MemOSSignal(BaseModel):
    """
    MemOS Signal format for Evolver input
    
    Written to: signals/inbound/YYYY-MM-DD.jsonl
    """
    type: str = "MemOSSignal"
    version: str = "1.0"
    timestamp: str
    source: str = "memos_local"
    query: MemOSSignalQuery
    results: MemOSSignalResults
    computed_signals: list[str] = Field(default_factory=list)
    
    @classmethod
    def create(
        cls,
        text: str,
        hits: Optional[list[dict[str, Any]]] = None,
        signals: Optional[list[str]] = None,
    ) -> MemOSSignal:
        """Factory method to create a new signal"""
        now = datetime.now(timezone.utc).isoformat()
        
        signal_hits = [
            MemOSSignalHit(**hit) if isinstance(hit, dict) else hit
            for hit in (hits or [])
        ]
        
        return cls(
            timestamp=now,
            query=MemOSSignalQuery(text=text),
            results=MemOSSignalResults(count=len(signal_hits), hits=signal_hits),
            computed_signals=signals or [],
        )
    
    def to_jsonl(self) -> str:
        """Serialize to JSONL format"""
        return self.model_dump_json() + "\n"
    
    @classmethod
    def from_jsonl(cls, line: str) -> MemOSSignal:
        """Deserialize from JSONL format"""
        return cls.model_validate_json(line)
    
    def to_markdown(self) -> str:
        """Convert to Markdown format for Evolver inbox"""
        lines = [
            f"# MemOS Signal - {self.timestamp}",
            "",
            "## Query",
            self.query.text,
            "",
            f"## Computed Signals",
            "(none)" if not self.computed_signals else ", ".join(self.computed_signals),
            "",
            f"## Results ({self.results.count})",
        ]
        
        for i, hit in enumerate(self.results.hits, 1):
            lines.extend([
                f"### Result {i}",
                f"- ID: {hit.id}",
                f"- Score: {hit.relevance_score}",
                f"- Tags: {', '.join(hit.tags)}",
                "",
                f"**Content:**",
                hit.original_excerpt,
                "",
            ])
        
        return "\n".join(lines)


def extract_keywords(query: str) -> list[str]:
    """
    Extract keywords from a query string
    Removes common stop words and punctuation
    """
    stop_words = {
        "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
        "have", "has", "had", "do", "does", "did", "will", "would", "could",
        "should", "may", "might", "can", "to", "of", "in", "for", "on", "with",
        "at", "by", "from", "as", "into", "through", "during", "before", "after",
        "and", "or", "but", "if", "then", "because", "so", "such", "that", "this",
        "these", "those", "it", "its", "i", "we", "you", "he", "she", "they",
    }
    
    import re
    words = re.sub(r"[^\w\s]", " ", query.lower()).split()
    return [w for w in words if len(w) > 2 and w not in stop_words]


def derive_signals(keywords: list[str]) -> list[str]:
    """
    Determine which Evolver signals to trigger based on keywords
    """
    signals: set[str] = set()
    lower_keywords = {k.lower() for k in keywords}
    
    for category, config in DEFAULT_TRIGGERS.items():
        for keyword in config.keywords:
            if any(
                keyword.lower() in k or k in keyword.lower()
                for k in lower_keywords
            ):
                signals.add(config.evo_signal.value)
                break
    
    return sorted(signals)


def simulate_memos_search(query: str) -> tuple[list[dict[str, Any]], list[str]]:
    """
    Simulate MemOS search for testing purposes
    Returns (hits, signals) tuple
    
    In production, this would call the actual MemOS search API
    """
    keywords = extract_keywords(query)
    signals = derive_signals(keywords)
    
    hits: list[dict[str, Any]] = []
    now = datetime.now(timezone.utc).isoformat()
    
    if "log_error" in signals:
        hits.append({
            "id": f"hit_{int(datetime.now(timezone.utc).timestamp() * 1000)}_1",
            "original_excerpt": "TypeError: Cannot read property 'foo' of undefined at line 42",
            "relevance_score": 0.95,
            "created_at": now,
            "tags": ["error", "TypeError", "bug"],
        })
    
    if "perf_bottleneck" in signals:
        hits.append({
            "id": f"hit_{int(datetime.now(timezone.utc).timestamp() * 1000)}_2",
            "original_excerpt": "Performance issue: Memory usage grew from 80MB to 500MB over 24h",
            "relevance_score": 0.88,
            "created_at": now,
            "tags": ["performance", "memory", "bottleneck"],
        })
    
    if "user_feature_request" in signals:
        hits.append({
            "id": f"hit_{int(datetime.now(timezone.utc).timestamp() * 1000)}_3",
            "original_excerpt": "User requested: Add support for batch processing of multiple files",
            "relevance_score": 0.82,
            "created_at": now,
            "tags": ["feature", "request", "enhancement"],
        })
    
    if "user_improvement_suggestion" in signals:
        hits.append({
            "id": f"hit_{int(datetime.now(timezone.utc).timestamp() * 1000)}_4",
            "original_excerpt": "Consider implementing caching to reduce repeated API calls",
            "relevance_score": 0.75,
            "created_at": now,
            "tags": ["improvement", "optimization", "suggestion"],
        })
    
    if not hits:
        hits.append({
            "id": f"hit_{int(datetime.now(timezone.utc).timestamp() * 1000)}_0",
            "original_excerpt": f"General note related to: {query}",
            "relevance_score": 0.6,
            "created_at": now,
            "tags": ["general", "note"],
        })
    
    return hits, signals

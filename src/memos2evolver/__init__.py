"""
memos2evolver
=============
MemOS Local ↔ EvoMap Evolver Bridge

A file-based bridge enabling bidirectional communication between
MemOS Local (memory system) and EvoMap Evolver (AI evolution engine).
"""

from .bridge import BridgeConfig, MemOS2EvolverBridge
from .capsule import (
    Confidence,
    EvolutionEvent,
    EvolutionKind,
    EvolutionSignal,
    MemOSTaskTemplate,
    Mutation,
    MutationCategory,
    Outcome,
    OutcomeStatus,
    event_to_task,
)
from .schema import (
    MemOSSignal,
    MemOSSignalHit,
    SignalType,
    TriggerPattern,
    DEFAULT_TRIGGERS,
    derive_signals,
    extract_keywords,
    simulate_memos_search,
)

__all__ = [
    # Bridge
    "BridgeConfig",
    "MemOS2EvolverBridge",
    # Schema
    "MemOSSignal",
    "MemOSSignalHit",
    "SignalType",
    "TriggerPattern",
    "DEFAULT_TRIGGERS",
    "extract_keywords",
    "derive_signals",
    "simulate_memos_search",
    # Capsule
    "EvolutionEvent",
    "EvolutionKind",
    "EvolutionSignal",
    "Mutation",
    "MutationCategory",
    "Outcome",
    "OutcomeStatus",
    "Confidence",
    "MemOSTaskTemplate",
    "event_to_task",
]

__version__ = "1.0.0"

"""
MemOS ↔ Evolver Bridge
======================
File-based bridge for MemOS Local and EvoMap Evolver
"""

from __future__ import annotations

import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Optional

import yaml

from .capsule import EvolutionEvent, MemOSTaskTemplate, event_to_task
from .memos_client import MemOSClient, create_memos_client
from .schema import (
    DEFAULT_TRIGGERS,
    MemOSSignal,
    derive_signals,
    extract_keywords,
    simulate_memos_search,
)


class BridgeConfig:
    """Configuration loader"""
    
    DEFAULT_CONFIG = {
        "bridge": {"name": "memos2evolver", "version": "1.0.0"},
        "memos2evolver": {
            "base_dir": "~/.openclaw/extensions/memos2evolver",
            "signals_inbound": "~/.openclaw/extensions/memos2evolver/signals/inbound",
            "signals_outbound": "~/.openclaw/extensions/memos2evolver/signals/outbound",
            "state_dir": "~/.openclaw/extensions/memos2evolver/state",
        },
        "evolver": {
            "memory_dir": "~/.openclaw/extensions/evolver/memory",
            "evolution_dir": "~/.openclaw/extensions/evolver/memory/evolution",
            "inbox_dir": "~/.openclaw/extensions/evolver/memory",
        },
        "memos": {
            "memory_dir": "~/.openclaw/workspace-fitz/memory",
            "tasks_dir": "~/.openclaw/workspace-fitz/tasks",
        },
        "sync": {"interval_seconds": 60, "batch_size": 10},
    }
    
    @classmethod
    def load(cls, config_path: Optional[str] = None) -> dict[str, Any]:
        """Load configuration from YAML file or use defaults"""
        if config_path and Path(config_path).exists():
            with open(config_path) as f:
                user_config = yaml.safe_load(f) or {}
            config = cls._merge_config(cls.DEFAULT_CONFIG, user_config)
        else:
            config = cls.DEFAULT_CONFIG
        
        # Expand tildes in paths
        return cls._expand_paths(config)
    
    @classmethod
    def _merge_config(cls, default: dict, user: dict) -> dict:
        """Deep merge user config into default"""
        result = default.copy()
        for key, value in user.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = cls._merge_config(result[key], value)
            else:
                result[key] = value
        return result
    
    @classmethod
    def _expand_paths(cls, config: dict) -> dict:
        """Expand ~ in all path values"""
        result = {}
        for key, value in config.items():
            if isinstance(value, dict):
                result[key] = cls._expand_paths(value)
            elif isinstance(value, str) and value.startswith("~"):
                result[key] = os.path.expanduser(value)
            else:
                result[key] = value
        return result


class DeduplicationFilter:
    """
    防重复过滤器

    机制说明：
    - B: 时间窗口 - 限定搜索范围（不是去重，是性能优化）
    - A: Results Hash - 检测同一Query在新窗口中的结果是否改变
    - C: 内容指纹 - 深度检测内容相似度（夜间低峰期可启用）
    """

    def __init__(self, state_dir: str, time_window_hours: int = 6):
        self.state_dir = Path(state_dir)
        self.time_window_hours = time_window_hours
        self.state_dir.mkdir(parents=True, exist_ok=True)

    def should_write_signal(
        self,
        query: str,
        current_hits: list[dict[str, Any]],
        enable_a_dedup: bool = True,
        enable_content_fingerprint: bool = False,
    ) -> tuple[bool, str]:
        """
        判断是否应该写入信号

        Args:
            query: 查询文本
            current_hits: 当前搜索结果
            enable_a_dedup: 启用A: Results Hash去重检查 (default True)
            enable_content_fingerprint: 启用C: 内容指纹检查 (default False)

        Returns:
            (should_write, reason) - 是否写入及原因
        """
        query_key = self._normalize_query(query)
        current_hash = self._compute_results_hash(current_hits)

        # A: Results Hash 检查 (可选)
        if enable_a_dedup:
            previous_hash = self._get_previous_results_hash(query_key)
            if previous_hash is not None:
                if current_hash == previous_hash:
                    return False, "A: Results hash unchanged, no evolution detected"
                # Hash changed = has evolution

        # C: 内容指纹检查 (可选)
        if enable_content_fingerprint:
            previous_fingerprint = self._get_previous_fingerprint(query_key)
            if previous_fingerprint is not None:
                similarity = self._jaccard_similarity(
                    self._extract_fingerprint(current_hits),
                    previous_fingerprint,
                )
                if similarity > 0.8:
                    return False, f"C: Content similarity {similarity:.2f} > 0.8, duplicate"

        # 记录本次结果用于下次比较
        self._save_results_hash(query_key, current_hash)
        self._save_fingerprint(query_key, self._extract_fingerprint(current_hits))

        return True, "Signal will be written"

    def _normalize_query(self, query: str) -> str:
        """标准化query作为存储key"""
        return query.lower().strip()

    def _compute_results_hash(self, hits: list[dict[str, Any]]) -> str:
        """计算结果hash"""
        import hashlib

        # 使用 hit ids 和 relevance scores 生成hash
        content = ";".join(
            f"{h.get('id', '')}:{h.get('relevance_score', 0):.2f}"
            for h in sorted(hits, key=lambda x: x.get("id", ""))
        )
        return hashlib.md5(content.encode()).hexdigest()[:16]

    def _extract_fingerprint(self, hits: list[dict[str, Any]]) -> set[str]:
        """提取内容指纹"""
        fingerprint: set[str] = set()
        for hit in hits:
            # 使用原始片段的前100字符作为指纹
            excerpt = hit.get("original_excerpt", "")[:100]
            if excerpt:
                fingerprint.add(excerpt)
        return fingerprint

    def _jaccard_similarity(self, set1: set[str], set2: set[str]) -> float:
        """计算Jaccard相似度"""
        if not set1 or not set2:
            return 0.0
        intersection = len(set1 & set2)
        union = len(set1 | set2)
        return intersection / union if union > 0 else 0.0

    def _get_state_file(self, query_key: str, suffix: str) -> Path:
        """获取状态文件路径"""
        safe_key = query_key.replace(" ", "_")[:50]
        return self.state_dir / f"dedup_{safe_key}_{suffix}.json"

    def _get_previous_results_hash(self, query_key: str) -> Optional[str]:
        """获取上次的results hash"""
        path = self._get_state_file(query_key, "hash")
        if path.exists():
            try:
                with open(path) as f:
                    data = json.load(f)
                    return data.get("hash")
            except (json.JSONDecodeError, IOError):
                pass
        return None

    def _save_results_hash(self, query_key: str, hash_value: str) -> None:
        """保存本次results hash"""
        path = self._get_state_file(query_key, "hash")
        with open(path, "w") as f:
            json.dump({"hash": hash_value, "updated_at": datetime.now().isoformat()}, f)

    def _get_previous_fingerprint(self, query_key: str) -> Optional[set[str]]:
        """获取上次的指纹"""
        path = self._get_state_file(query_key, "fp")
        if path.exists():
            try:
                with open(path) as f:
                    data = json.load(f)
                    return set(data.get("fingerprint", []))
            except (json.JSONDecodeError, IOError):
                pass
        return None

    def _save_fingerprint(self, query_key: str, fingerprint: set[str]) -> None:
        """保存本次指纹"""
        path = self._get_state_file(query_key, "fp")
        with open(path, "w") as f:
            json.dump({
                "fingerprint": list(fingerprint),
                "updated_at": datetime.now().isoformat(),
            }, f)


class MemOS2EvolverBridge:
    """
    Bridge between MemOS Local and EvoMap Evolver
    
    Architecture (Plan B - File-based):
    ```
    MemOS search() → JSONL signal file → Evolver reads
                                            ↓
                          Evolver writes → memory_graph.jsonl
                                            ↓
    MemOS reads ← JSONL capsule file ← Bridge parses
           ↓
    MemOS Task created
    ```
    """
    
    def __init__(self, config_path: Optional[str] = None):
        self.config = BridgeConfig.load(config_path)
        self._ensure_dirs()
    
    def _ensure_dirs(self) -> None:
        """Ensure all required directories exist"""
        dirs = [
            self.config["memos2evolver"]["signals_inbound"],
            self.config["memos2evolver"]["signals_outbound"],
            self.config["memos2evolver"]["state_dir"],
        ]
        for d in dirs:
            Path(d).mkdir(parents=True, exist_ok=True)
    
    # ==========================================================
    # MemOS → Evolver: Signal Writing
    # ==========================================================
    
    def write_signal(
        self,
        query: str,
        hits: Optional[list[dict[str, Any]]] = None,
        keywords: Optional[list[str]] = None,
    ) -> str:
        """
        Write a signal file for Evolver to consume (simulated search)
        
        Args:
            query: The search query or text that triggered this signal
            hits: Optional MemOS search hits (if None, will simulate)
            keywords: Optional pre-extracted keywords
        
        Returns:
            Path to the written signal file
        """
        # Auto-detect if hits not provided
        if hits is None:
            hits, computed_signals = simulate_memos_search(query)
        else:
            computed_signals = keywords or []
        
        # Derive signals from keywords if not provided
        if not computed_signals and keywords is None:
            kw = keywords or extract_keywords(query)
            computed_signals = derive_signals(kw)
        
        # Create signal
        signal = MemOSSignal.create(
            text=query,
            hits=hits,
            signals=computed_signals,
        )
        
        # Write to JSONL file (daily rotation)
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filepath = Path(self.config["memos2evolver"]["signals_inbound"]) / f"{date_str}.jsonl"
        filepath.parent.mkdir(parents=True, exist_ok=True)
        
        with open(filepath, "a") as f:
            f.write(signal.to_jsonl())
        
        return str(filepath)
    
    def write_signal_from_memos(
        self,
        query: str,
        max_results: int = 10,
        role: Optional[str] = "assistant",
        time_window_hours: Optional[int] = 6,
        enable_a_dedup: bool = True,
        enable_content_fingerprint: bool = False,
    ) -> str:
        """
        Write a signal file using real MemOS search API

        Args:
            query: The search query
            max_results: Maximum MemOS search results
            role: Role filter (user/assistant/system)
            time_window_hours: Time window to limit search scope (B机制).
                              None to search all history.
            enable_a_dedup: Enable A: Results Hash deduplication (default True)
            enable_content_fingerprint: Enable C: content fingerprint (default False)

        Returns:
            Path to the written signal file, or empty string if skipped
        """
        # A/C: 防重复检查
        dedup = DeduplicationFilter(
            state_dir=self.config["memos2evolver"]["state_dir"],
            time_window_hours=time_window_hours or 6,
        )

        try:
            # Use real MemOS search (with B: 时间窗口限定搜索范围)
            memos_client = create_memos_client()
            hits, computed_signals = memos_client.search(
                query=query,
                max_results=max_results,
                role=role,
                time_window_hours=time_window_hours,
            )

            print(f"[Bridge] MemOS search returned {len(hits)} hits (window={time_window_hours}h)")

        except Exception as e:
            print(f"[Bridge] MemOS search failed: {e}, falling back to simulation")
            hits, computed_signals = simulate_memos_search(query)

        # A/C: 去重检查
        should_write, reason = dedup.should_write_signal(
            query=query,
            current_hits=hits,
            enable_a_dedup=enable_a_dedup,
            enable_content_fingerprint=enable_content_fingerprint,
        )

        print(f"[Bridge] Deduplication check: {reason}")

        if not should_write:
            print(f"[Bridge] Signal skipped (duplicate)")
            return ""

        # Create signal
        signal = MemOSSignal.create(
            text=query,
            hits=hits,
            signals=computed_signals,
        )

        # Write to JSONL file (daily rotation)
        date_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        filepath = Path(self.config["memos2evolver"]["signals_inbound"]) / f"{date_str}.jsonl"
        filepath.parent.mkdir(parents=True, exist_ok=True)

        with open(filepath, "a") as f:
            f.write(signal.to_jsonl())

        # Also copy to Evolver inbox
        self.copy_to_evolver_inbox(signal)

        return str(filepath)
    
    def copy_to_evolver_inbox(self, signal: MemOSSignal) -> str:
        """
        Copy signal as Markdown to Evolver inbox for immediate detection
        
        Args:
            signal: The MemOSSignal to copy
        
        Returns:
            Path to the written inbox file
        """
        inbox_dir = Path(self.config["evolver"]["inbox_dir"])
        inbox_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate unique filename with timestamp
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
        filename = f"signal-{timestamp}.md"
        filepath = inbox_dir / filename
        
        with open(filepath, "w") as f:
            f.write(signal.to_markdown())
        
        return str(filepath)
    
    def write_signal_for_evolver(
        self,
        query: str,
        hits: Optional[list[dict[str, Any]]] = None,
        keywords: Optional[list[str]] = None,
    ) -> str:
        """
        Convenience method: write to both JSONL and Evolver inbox
        
        Returns:
            Path to the JSONL signal file
        """
        # Auto-detect signals if not provided
        if hits is None:
            hits, derived_signals = simulate_memos_search(query)
            computed_signals = derived_signals
        else:
            if keywords is None:
                kw = extract_keywords(query)
                computed_signals = derive_signals(kw)
            else:
                computed_signals = derive_signals(keywords)
        
        # Write JSONL signal
        filepath = self.write_signal(query, hits, computed_signals)
        
        # Also create signal object for inbox copy
        signal = MemOSSignal.create(
            text=query,
            hits=hits,
            signals=computed_signals,
        )
        
        self.copy_to_evolver_inbox(signal)
        
        return filepath
    
    # ==========================================================
    # Evolver → MemOS: Capsule Reading
    # ==========================================================
    
    def get_last_sync_timestamp(self) -> Optional[str]:
        """Get the last sync timestamp from state"""
        state_file = Path(self.config["memos2evolver"]["state_dir"]) / "last_sync.json"
        
        if state_file.exists():
            with open(state_file) as f:
                data = json.load(f)
                return data.get("last_event_ts")
        
        return None
    
    def update_last_sync(self, timestamp: str) -> None:
        """Update the last sync timestamp in state"""
        state_file = Path(self.config["memos2evolver"]["state_dir"]) / "last_sync.json"
        state_file.parent.mkdir(parents=True, exist_ok=True)
        
        with open(state_file, "w") as f:
            json.dump({
                "last_event_ts": timestamp,
                "updated_at": datetime.now(timezone.utc).isoformat(),
            }, f, indent=2)
    
    def read_evolver_events(self, since_ts: Optional[str] = None) -> list[EvolutionEvent]:
        """
        Read new EvolutionEvents from Evolver's memory_graph.jsonl
        
        Args:
            since_ts: Only read events after this timestamp (ISO format)
        
        Returns:
            List of new EvolutionEvents
        """
        graph_file = Path(self.config["evolver"]["evolution_dir"]) / "memory_graph.jsonl"
        
        if not graph_file.exists():
            return []
        
        events = []
        last_ts = None
        
        with open(graph_file) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                
                try:
                    event = EvolutionEvent.from_jsonl(line)
                    
                    # Filter by timestamp if provided
                    if since_ts and event.ts <= since_ts:
                        continue
                    
                    events.append(event)
                    last_ts = event.ts
                    
                except Exception as e:
                    # Skip malformed lines
                    print(f"[Bridge] Warning: Failed to parse event: {e}")
                    continue
        
        # Update last sync if we read new events
        if last_ts:
            self.update_last_sync(last_ts)
        
        return events
    
    def to_mem_os_tasks(self, events: list[EvolutionEvent]) -> list[MemOSTaskTemplate]:
        """
        Convert EvolutionEvents to MemOS Task templates
        
        Args:
            events: List of EvolutionEvents to convert
        
        Returns:
            List of MemOS Task templates
        """
        return [event_to_task(event) for event in events]
    
    def read_evolver_capsules(self) -> list[EvolutionEvent]:
        """
        Alias for read_evolver_events() - read capsules from Evolver output
        
        Returns:
            List of new EvolutionEvents
        """
        since_ts = self.get_last_sync_timestamp()
        return self.read_evolver_events(since_ts)
    
    # ==========================================================
    # Sync Operations
    # ==========================================================
    
    def sync_once(self) -> dict[str, Any]:
        """
        Perform a one-time sync: read capsules, create tasks
        
        Returns:
            Sync result with counts
        """
        events = self.read_evolver_capsules()
        task_templates = self.to_mem_os_tasks(events)
        
        # Create actual MemOS tasks
        memos_client = create_memos_client()
        created_tasks = self.create_mem_os_tasks(memos_client, task_templates)
        
        result = {
            "events_read": len(events),
            "tasks_created": len(created_tasks),
            "tasks": created_tasks,
            "last_sync": self.get_last_sync_timestamp(),
        }
        
        return result
    
    def create_mem_os_tasks(
        self,
        memos_client: MemOSClient,
        task_templates: list[MemOSTaskTemplate],
    ) -> list[str]:
        """
        Create MemOS tasks from templates
        
        Args:
            memos_client: MemOS client instance
            task_templates: List of task templates
        
        Returns:
            List of created task IDs
        """
        created_ids = []
        
        for template in task_templates:
            task_id = memos_client.create_task(
                title=template.summary,
                summary=template.description,
                status="active",
                owner="agent:evolver-bridge",
                topic=",".join(template.tags[:3]) if template.tags else None,
            )
            
            if task_id:
                created_ids.append(task_id)
                
                # Also write markdown to outbound for debugging
                outbound_dir = Path(self.config["memos2evolver"]["signals_outbound"])
                outbound_dir.mkdir(parents=True, exist_ok=True)
                
                task_file = outbound_dir / f"{task_id}.md"
                with open(task_file, "w") as f:
                    f.write(template.to_markdown())
        
        return created_ids
    
    def get_status(self) -> dict[str, Any]:
        """Get bridge status"""
        return {
            "config": {
                "base_dir": self.config["memos2evolver"]["base_dir"],
                "signals_inbound": self.config["memos2evolver"]["signals_inbound"],
                "signals_outbound": self.config["memos2evolver"]["signals_outbound"],
                "evolver_memory": self.config["evolver"]["memory_dir"],
                "evolver_evolution": self.config["evolver"]["evolution_dir"],
            },
            "last_sync": self.get_last_sync_timestamp(),
            "inbound_dir_exists": Path(self.config["memos2evolver"]["signals_inbound"]).exists(),
            "evolver_memory_exists": Path(self.config["evolver"]["memory_dir"]).exists(),
        }

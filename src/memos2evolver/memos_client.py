"""
MemOS Client
=============
Python client for MemOS Local search API

Since MemOS is a Node.js plugin with complex internal state (ESM modules,
vector embeddings, etc.), this client provides two access patterns:

1. **Direct SQLite FTS5 access** - for keyword search (works out of the box)
2. **Subprocess Node.js API** - for full search with vector similarity (requires Node.js)

The SQLite direct access is sufficient for most signal detection use cases.
"""

from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from .schema import MemOSSignalHit


def generate_task_id() -> str:
    """Generate a unique task ID (UUID v4 style)"""
    import uuid
    return str(uuid.uuid4())


class MemOSClient:
    """
    Client for MemOS Local search

    Provides keyword search via direct SQLite FTS5 access.
    For full vector + FTS + MMR search, use the Node.js API.
    """

    DEFAULT_DB_PATH = "~/.openclaw/memos-local/memos.db"
    FTS_TABLE = "chunks"

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = os.path.expanduser(db_path or self.DEFAULT_DB_PATH)
        self._ensure_db()

    def _ensure_db(self) -> bool:
        """Check if MemOS database exists"""
        return Path(self.db_path).exists()

    def search(
        self,
        query: str,
        max_results: int = 10,
        min_score: float = 0.0,
        role: Optional[str] = None,
        time_window_hours: Optional[int] = None,
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """
        Search MemOS memory using FTS5 keyword matching

        Args:
            query: Search query text
            max_results: Maximum number of results to return
            min_score: Minimum relevance score (0.0-1.0)
            role: Optional role filter (user/assistant/system/tool)
            time_window_hours: Optional time window to limit search scope (B mechanism)
                              If provided, only searches data within the last N hours.

        Returns:
            Tuple of (hits, derived_signals)

        Note:
            This uses SQLite FTS5 for keyword search only.
            For full vector semantic search, use the Node.js API.
        """
        if not self._ensure_db():
            print(f"[MemOS] Warning: Database not found at {self.db_path}")
            return [], []

        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            # FTS5 search query
            fts_query = self._build_fts_query(query)

            # Build SQL with optional time window filter (B: 限定搜索范围)
            sql_parts = [
                """SELECT
                    c.id as chunk_id,
                    c.content as original_excerpt,
                    c.role,
                    c.summary,
                    c.task_id,
                    c.skill_id,
                    c.owner,
                    c.created_at
                FROM chunks_fts f
                JOIN chunks c ON c.rowid = f.rowid
                WHERE chunks_fts MATCH ?""",
            ]
            sql_params: list[Any] = [fts_query]

            # B: 时间窗口 - 限定搜索范围，不是去重
            if time_window_hours is not None and time_window_hours > 0:
                # MemOS stores created_at as milliseconds timestamp
                import time as time_module
                cutoff_ms = int(time_module.time() * 1000) - (time_window_hours * 60 * 60 * 1000)
                sql_parts.append("AND c.created_at > ?")
                sql_params.append(cutoff_ms)

            if role:
                sql_parts.append("AND c.role = ?")
                sql_params.append(role)

            sql_parts.append("LIMIT ?")
            sql_params.append(max_results)

            sql = " ".join(sql_parts)
            cursor.execute(sql, sql_params)
            rows = cursor.fetchall()

            hits = []
            for row in rows:
                hit = {
                    "id": row["chunk_id"],
                    "original_excerpt": row["original_excerpt"][:500] if row["original_excerpt"] else "",
                    "relevance_score": 0.5,  # Default score since we removed bm25
                    "created_at": datetime.fromtimestamp(
                        row["created_at"] / 1000, tz=timezone.utc
                    ).isoformat() if row["created_at"] else datetime.now(timezone.utc).isoformat(),
                    "tags": [row["role"] if row["role"] else "unknown", row["task_id"] if row["task_id"] else "no-task"],
                }
                hits.append(hit)
            
            conn.close()
            
            # Derive signals from keywords
            keywords = self._extract_keywords(query)
            signals = self._derive_signals(keywords)
            
            return hits, signals

        except sqlite3.OperationalError as e:
            print(f"[MemOS] FTS search error: {e}")
            return [], []

    def _build_fts_query(self, query: str) -> str:
        """Convert user query to FTS5 query"""
        # Handle boolean operators
        if " OR " in query.upper():
            terms = query.upper().replace(" OR ", " ").split()
            return " OR ".join(f'"{t}"' for t in terms if t)
        elif " AND " in query.upper():
            terms = query.upper().replace(" AND ", " ").split()
            return " AND ".join(f'"{t}"' for t in terms if t)
        else:
            # Simple phrase search
            words = query.split()
            return " ".join(f'"{w}"' for w in words if w)

    def _extract_keywords(self, query: str) -> list[str]:
        """Extract keywords from query"""
        stop_words = {
            "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
            "have", "has", "had", "do", "does", "did", "will", "would", "could",
            "should", "may", "might", "can", "to", "of", "in", "for", "on", "with",
            "at", "by", "from", "as", "into", "through", "during", "before", "after",
            "and", "or", "but", "if", "then", "because", "so", "such", "that", "this",
        }

        import re
        words = re.sub(r"[^\w\s]", " ", query.lower()).split()
        return [w for w in words if len(w) > 2 and w not in stop_words]

    def _derive_signals(self, keywords: list[str]) -> list[str]:
        """Derive Evolver signals from keywords"""
        from .schema import DEFAULT_TRIGGERS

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

    def search_via_node(
        self,
        query: str,
        max_results: int = 10,
        role: Optional[str] = None,
    ) -> dict[str, Any]:
        """
        Search using Node.js subprocess (full MemOS API)

        This launches a Node.js process to call the actual MemOS search API.
        Use this for full vector + FTS + MMR search.

        Args:
            query: Search query text
            max_results: Maximum results
            role: Role filter

        Returns:
            MemOS search result as dict
        """
        script_path = Path(__file__).parent.parent / "scripts" / "memos_search.js"

        if not script_path.exists():
            return {"error": f"Script not found: {script_path}"}

        cmd = [
            "node",
            str(script_path),
            query,
            "--maxResults", str(max_results),
        ]
        if role:
            cmd.extend(["--role", role])

        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=30,
                cwd=str(script_path.parent.parent),
            )

            if result.returncode != 0:
                return {"error": result.stderr}

            return json.loads(result.stdout)

        except subprocess.TimeoutExpired:
            return {"error": "Search timeout (>30s)"}
        except Exception as e:
            return {"error": str(e)}

    def create_task(
        self,
        title: str,
        summary: str,
        status: str = "active",
        owner: str = "agent:evolver-bridge",
        topic: Optional[str] = None,
        skill_status: Optional[str] = None,
        skill_reason: Optional[str] = None,
    ) -> Optional[str]:
        """
        Create a new task in MemOS

        Args:
            title: Task title
            summary: Task summary/description
            status: Task status (active/completed/skipped)
            owner: Owner identifier
            topic: Optional topic/category
            skill_status: Optional skill-related status
            skill_reason: Optional skill-related reason

        Returns:
            Task ID if successful, None otherwise
        """
        if not self._ensure_db():
            print(f"[MemOS] Warning: Database not found at {self.db_path}")
            return None

        try:
            task_id = generate_task_id()
            now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO tasks (
                    id, session_key, title, summary, status,
                    started_at, updated_at, owner, topic,
                    skill_status, skill_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                task_id,
                f"agent:evolver-bridge:{task_id[:8]}",
                title,
                summary,
                status,
                now_ms,
                now_ms,
                owner,
                topic,
                skill_status,
                skill_reason,
            ))

            conn.commit()
            conn.close()

            print(f"[MemOS] Created task: {task_id} - {title}")
            return task_id

        except sqlite3.Error as e:
            print(f"[MemOS] Error creating task: {e}")
            return None

    def get_task(self, task_id: str) -> Optional[dict[str, Any]]:
        """
        Get a task by ID

        Args:
            task_id: Task ID

        Returns:
            Task dict or None if not found
        """
        if not self._ensure_db():
            return None

        try:
            conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute("SELECT * FROM tasks WHERE id = ?", (task_id,))
            row = cursor.fetchone()
            conn.close()

            if row:
                return dict(row)
            return None

        except sqlite3.Error as e:
            print(f"[MemOS] Error getting task: {e}")
            return None

    def update_task_status(
        self,
        task_id: str,
        status: str,
        ended_at: Optional[int] = None,
    ) -> bool:
        """
        Update task status

        Args:
            task_id: Task ID
            status: New status
            ended_at: End timestamp in ms (if completing)

        Returns:
            True if successful
        """
        if not self._ensure_db():
            return False

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()

            now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)

            if ended_at:
                cursor.execute("""
                    UPDATE tasks
                    SET status = ?, ended_at = ?, updated_at = ?
                    WHERE id = ?
                """, (status, ended_at, now_ms, task_id))
            else:
                cursor.execute("""
                    UPDATE tasks
                    SET status = ?, updated_at = ?
                    WHERE id = ?
                """, (status, now_ms, task_id))

            conn.commit()
            conn.close()

            return cursor.rowcount > 0

        except sqlite3.Error as e:
            print(f"[MemOS] Error updating task: {e}")
            return False


def create_memos_client() -> MemOSClient:
    """Factory function to create MemOS client with proper path resolution"""
    # Try default location first
    db_path = os.path.expanduser(MemOSClient.DEFAULT_DB_PATH)

    if Path(db_path).exists():
        return MemOSClient(db_path)

    # Try alternative locations
    alt_paths = [
        "~/.openclaw/memos-local/memos.db",
        "~/.local/share/memos/memos.db",
    ]

    for alt_path in alt_paths:
        expanded = os.path.expanduser(alt_path)
        if Path(expanded).exists():
            return MemOSClient(expanded)

    # Return client anyway - it will report missing DB
    return MemOSClient()

import sqlite3
import threading
import json
import logging
from typing import List, Dict, Any, Optional

logger = logging.getLogger("MemoryStore")

class MemoryStore:
    """
    Lightweight, thread-safe SQLite wrapper for Operational Memory.
    Stores raw events and aggregated behavioral associations.
    """
    def __init__(self, db_path: str = "logs/operational_memory.db"):
        self.db_path = db_path
        self._lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        """Initializes schema if it doesn't exist."""
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # Raw events for short-term sequential tracking (TTL: 30 days)
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        timestamp REAL NOT NULL,
                        category TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        source_device TEXT NOT NULL,
                        payload_json TEXT NOT NULL
                    )
                ''')
                
                # Associated pairs: "A usually follows B"
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS associations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        source_context TEXT NOT NULL,
                        target_context TEXT NOT NULL,
                        association_type TEXT NOT NULL, 
                        weight REAL DEFAULT 1.0,
                        last_seen REAL NOT NULL,
                        UNIQUE(source_context, target_context, association_type)
                    )
                ''')
                
                # Temporal context: "App X is usually used at time Y"
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS temporal_stats (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        context_key TEXT NOT NULL,
                        time_bucket TEXT NOT NULL, 
                        frequency INTEGER DEFAULT 1,
                        UNIQUE(context_key, time_bucket)
                    )
                ''')
                
                conn.commit()

    def record_event(self, timestamp: float, category: str, event_type: str, device: str, payload: dict):
        """Records a single semantic event into the time-series log."""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute('''
                        INSERT INTO events (timestamp, category, event_type, source_device, payload_json)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (timestamp, category, event_type, device, json.dumps(payload)))
                    conn.commit()
            except Exception as e:
                logger.error(f"Failed to record memory event: {e}")

    def update_association(self, source: str, target: str, assoc_type: str, timestamp: float, weight_delta: float = 1.0):
        """Increments the statistical weight of a relationship (e.g. 'coding' -> 'vscode')."""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute('''
                        INSERT INTO associations (source_context, target_context, association_type, weight, last_seen)
                        VALUES (?, ?, ?, ?, ?)
                        ON CONFLICT(source_context, target_context, association_type) 
                        DO UPDATE SET weight = weight + ?, last_seen = ?
                    ''', (source, target, assoc_type, weight_delta, timestamp, weight_delta, timestamp))
                    conn.commit()
            except Exception as e:
                logger.error(f"Failed to update association: {e}")

    def increment_temporal_stat(self, context_key: str, time_bucket: str):
        """Records that an activity happened at a specific time of day/week."""
        with self._lock:
            try:
                with sqlite3.connect(self.db_path) as conn:
                    cursor = conn.cursor()
                    cursor.execute('''
                        INSERT INTO temporal_stats (context_key, time_bucket, frequency)
                        VALUES (?, ?, 1)
                        ON CONFLICT(context_key, time_bucket)
                        DO UPDATE SET frequency = frequency + 1
                    ''', (context_key, time_bucket))
                    conn.commit()
            except Exception as e:
                logger.error(f"Failed to increment temporal stat: {e}")

    def query_recent_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Fetches the most recent raw events for sequence detection."""
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT timestamp, category, event_type, source_device, payload_json 
                    FROM events ORDER BY timestamp DESC LIMIT ?
                ''', (limit,))
                rows = cursor.fetchall()
                return [{
                    "timestamp": r[0],
                    "category": r[1],
                    "event_type": r[2],
                    "device": r[3],
                    "payload": json.loads(r[4])
                } for r in rows]

    def get_strong_associations(self, source: str, assoc_type: str, min_weight: float = 5.0) -> List[Dict[str, Any]]:
        """Queries associated patterns. E.g., 'What apps are used during CODING?'"""
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    SELECT target_context, weight, last_seen 
                    FROM associations 
                    WHERE source_context = ? AND association_type = ? AND weight >= ?
                    ORDER BY weight DESC
                ''', (source, assoc_type, min_weight))
                rows = cursor.fetchall()
                return [{"target": r[0], "weight": r[1], "last_seen": r[2]} for r in rows]

    def prune_old_events(self, cutoff_timestamp: float):
        """Deletes raw events older than cutoff_timestamp to prevent database bloat."""
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('DELETE FROM events WHERE timestamp < ?', (cutoff_timestamp,))
                conn.commit()

    def decay_associations(self, decay_factor: float = 0.9, min_weight: float = 0.5):
        """Multiplies all association weights by decay_factor, deleting those below min_weight."""
        with self._lock:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('UPDATE associations SET weight = weight * ?', (decay_factor,))
                cursor.execute('DELETE FROM associations WHERE weight < ?', (min_weight,))
                conn.commit()

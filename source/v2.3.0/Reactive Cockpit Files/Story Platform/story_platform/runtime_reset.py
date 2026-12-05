"""Graph-scoped reset of durable runtime state, with recoverable backups.

Call with the runtime stopped, before constructing any runtime components.
Logs and other graphs are deliberately retained.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


STATE_PREFIXES = (
    "state", "environment_state", "navigation_state", "time_gate_state",
    "scan_state", "developer_session", "wind_cycles", "location_unlocks",
)


def reset_graph_state(runtime_dir: Path, graph_id: str) -> list[Path]:
    if not graph_id or any(char in graph_id for char in ("/", "\\", "\x00")) or graph_id in {".", ".."}:
        raise ValueError("Invalid graph ID for runtime reset")
    paths = [runtime_dir / f"{prefix}_{graph_id}.json" for prefix in STATE_PREFIXES]
    existing = [path for path in paths if path.is_file()]
    if not existing:
        return []
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f") + "_" + uuid4().hex[:8]
    backups = []
    for path in existing:
        backup = path.with_name(path.stem + f"_backup_{stamp}.json")
        path.replace(backup)
        backups.append(backup)
    return backups


def clear_orphaned_graph_state(runtime_dir: Path, graph_id: str) -> list[Path]:
    """A missing story state means a new run, never resume its old side state."""
    if (runtime_dir / f"state_{graph_id}.json").exists():
        return []
    return reset_graph_state(runtime_dir, graph_id)

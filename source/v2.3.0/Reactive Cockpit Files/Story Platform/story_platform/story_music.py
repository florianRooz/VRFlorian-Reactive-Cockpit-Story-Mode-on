"""Durable authored music intent; temporary environment ducking is separate."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any


def update_music(current: dict[str, Any] | None, command: dict[str, Any]):
    payload = command.get("payload") or {}
    if not isinstance(payload, dict) or command.get("channel") != "audio" or payload.get("layer") != "music":
        return current, False
    action = payload.get("action")
    if action == "play_layer":
        # A one-shot replacement ends the previous loop's ownership too.
        if payload.get("loop") is True and payload.get("asset"):
            return copy.deepcopy(payload), True
        return None, True
    if action == "stop_layer":
        return None, True
    if action == "set_layer_volume" and current is not None:
        result = copy.deepcopy(current)
        result["volume"] = payload.get("volume", 1.0)
        if "transition_seconds" in payload:
            result["transition_seconds"] = payload["transition_seconds"]
        return result, True
    return current, False


def migrate_music(state: dict[str, Any], graph_id: str, outbox: Path, cutoff: str | None = None) -> None:
    """Upgrade old saves using only commands within this saved playthrough.

    Never replay commands as effects. A reset creates a state with this field
    already present, so old outbox records cannot resurrect a prior run.
    """
    if "story_music" in state:
        return
    state["story_music"] = None
    times = [v for v in state.get("entered_at", {}).values() if isinstance(v, str)]
    end = cutoff or state.get("updated_at")
    if not times or not end or not outbox.is_file():
        return
    start = min(times)
    with outbox.open(encoding="utf-8") as stream:
        for line in stream:
            try:
                command = json.loads(line)
            except (ValueError, TypeError):
                continue
            if not isinstance(command, dict) or command.get("graph_id") != graph_id:
                continue
            if not start <= str(command.get("at", "")) <= end:
                continue
            state["story_music"], _ = update_music(state["story_music"], command)

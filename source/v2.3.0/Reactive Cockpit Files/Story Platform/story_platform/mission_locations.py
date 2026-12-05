"""Run-scoped destinations; explicit mission reset clears prior discoveries."""
import json
from .storage import atomic_write_json

def _read(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def destinations(graph_path, graph_id, nodes):
    catalogue = _read(graph_path.with_name("mission_locations.json"))
    if catalogue.get("graph_id") == graph_id:
        return catalogue.get("locations", [])
    # Other missions: capture their authored clipboard destinations as they are revealed.
    rows = {}
    for node_id, node in nodes.items():
        for effect in node.get("on_enter", []):
            if effect.get("channel") == "clipboard":
                name = str(effect.get("payload", {}).get("text", "")).strip()
                if name and "\n" not in name and not name.startswith(("http:", "https:")):
                    rows.setdefault(name.casefold(), {"id": name.casefold(), "label": name, "system": name, "unlock_on": []})["unlock_on"].append(node_id)
    return list(rows.values())

def remember(graph, runtime, state, entering=None):
    rows = destinations(graph.path, graph.graph_id, graph.nodes)
    path = runtime / ("location_unlocks_" + graph.graph_id + ".json")
    data = _read(path)
    unlocked = set(data.get("unlocked", [])) if data.get("schema") == "mission.locations.v2" and data.get("graph_id") == graph.graph_id else set()
    seen = {k for k,v in state.get("visits", {}).items() if v} | set(state.get("completed_nodes", []))
    if entering:
        seen.add(entering)
    updated = unlocked | {r["id"] for r in rows if seen.intersection(r.get("unlock_on", []))}
    if updated != unlocked or data.get("schema") != "mission.locations.v2":
        atomic_write_json(path, {"schema": "mission.locations.v2", "graph_id": graph.graph_id, "unlocked": sorted(updated)})

def visible(graph_path, graph_id, nodes, runtime, state):
    data = _read(runtime / ("location_unlocks_" + graph_id + ".json"))
    unlocked = set(data.get("unlocked", [])) if data.get("graph_id") == graph_id and data.get("schema") == "mission.locations.v2" else set()
    seen = {k for k,v in state.get("visits", {}).items() if v} | set(state.get("completed_nodes", []))
    return [{"label": r["label"], "system": r["system"]} for r in destinations(graph_path, graph_id, nodes)
            if r["id"] in unlocked or seen.intersection(r.get("unlock_on", []))]

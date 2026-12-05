"""Persisted real-time mission countdowns; the reader interpolates locally."""
from __future__ import annotations

import copy
import math
import time
from typing import Any

from .predicates import evaluate


def remaining(clock: dict[str, Any], now: float | None = None) -> float:
    if clock.get("status") == "running":
        return max(0.0, float(clock["deadline"]) - (time.time() if now is None else now))
    return max(0.0, float(clock.get("remaining_seconds", 0)))


def display_clock(clock: dict[str, Any], now: float | None = None) -> dict[str, Any]:
    seconds = remaining(clock, now)
    milliseconds = max(0, math.ceil(seconds * 1000))
    hours, rest = divmod(milliseconds, 3600000)
    minutes, rest = divmod(rest, 60000)
    whole, fraction = divmod(rest, 1000)
    ratio = seconds / max(float(clock.get("duration_seconds", 1)), .001)
    color = "#a83232" if ratio <= .05 else "#e58b25" if ratio <= .10 else "#26864e"
    return {"text": f"{hours:02d}:{minutes:02d}:{whole:02d}.{fraction:03d}",
            "color": color, "label": str(clock.get("label") or clock.get("name", "COUNTDOWN")),
            "status": clock.get("status", "running")}


class CountdownRuntimeMixin:
    def _countdown_effect(self, effect: dict[str, Any], node_id: str) -> None:
        clocks = self.state.setdefault("countdowns", {})
        name, action = effect["name"], effect["action"]
        now = time.time()
        clock = clocks.get(name)
        if action == "start":
            # Duplicate start signals cannot extend a live timer. A completed
            # or expired timer can be started again when its node is re-entered.
            if clock and clock.get("status") in {"running", "paused"}:
                return
            duration = float(effect["duration_seconds"])
            snapshot = copy.deepcopy(getattr(self, "_countdown_entry_snapshot", {}))
            clocks[name] = {
                "name": name, "label": effect.get("label") or name,
                "status": "running", "duration_seconds": duration,
                "deadline": now + duration, "remaining_seconds": duration,
                "start_node": node_id, "retry_node": effect.get("retry_node") or node_id,
                "retry_when": copy.deepcopy(effect.get("retry_when", {"signal": "control.accept"})),
                "failure_message": effect.get("failure_message") or "Time ran out. Press your Accept control to try again.",
                "snapshot": snapshot,
                **({"on_expire": copy.deepcopy(effect["on_expire"])} if "on_expire" in effect else {}),
            }
        elif clock and action == "pause" and clock.get("status") == "running":
            clock.update(remaining_seconds=remaining(clock, now), status="paused")
        elif clock and action == "resume" and clock.get("status") == "paused":
            clock.update(deadline=now + remaining(clock, now), status="running")
        elif clock and action in {"complete", "cancel"} and clock.get("status") in {"running", "paused"}:
            clock.update(remaining_seconds=remaining(clock, now), status="completed" if action == "complete" else "cancelled")
        else:
            return
        self._event("countdown." + {"start": "started", "pause": "paused", "resume": "resumed",
                                   "complete": "completed", "cancel": "cancelled"}[action], name=name, node=node_id)

    def _poll_countdowns(self, world=None) -> bool:
        clocks = self.state.get("countdowns", {})
        due = [c for c in clocks.values() if c.get("status") == "running" and remaining(c) <= 0]
        if not due:
            return False
        deferred = set()
        # Optional deadlines run effects without rewinding mission progress.
        for clock in sorted(due, key=lambda c: c["deadline"]):
            event = {"name": "countdown." + clock["name"] + ".expiring", "source":"clock", "data":{}}
            # Only explicitly authored expiry edges participate. Ordinary retry is unchanged.
            routes = [(node,e) for node in self.state["active_nodes"] for e in self.graph.outgoing(node)
                      if {"signal":event["name"]} in e.get("when",{}).get("all",[])]
            if routes and (not world or not world.get("location",{}).get("system")):
                deferred.add(clock["name"])
                continue
            for node,e in routes:
                if evaluate(e["when"], self._context(node,event,world)):
                    clock.update(status="expired", remaining_seconds=0)
                    self._event("countdown.expired", name=clock["name"], mode="branch")
                    self._transition(node,e,event)
                    self.save()
                    self._drain_immediate(event,world)
                    return True
            effects = clock.get("on_expire")
            if effects is None:
                # Also support a timer already running when this graph was updated.
                node = self.graph.nodes.get(clock.get("start_node"), {})
                start = next((e for e in node.get("on_enter", [])
                              if e.get("type") == "countdown" and e.get("action") == "start"
                              and e.get("name") == clock.get("name")), {})
                effects = start.get("on_expire")
            if isinstance(effects, list):
                clock.update(status="expired", remaining_seconds=0)
                for effect in effects:
                    self._apply_effect(copy.deepcopy(effect), clock["start_node"])
                self._event("countdown.expired", name=clock["name"], mode="effects")
                self.save()
        due = [c for c in due if c.get("status") == "running" and c["name"] not in deferred]
        if not due:
            return False
        clock = min(due, key=lambda c: c["deadline"])
        for other in clocks.values():
            if other.get("status") in {"running", "paused"}:
                other.update(remaining_seconds=remaining(other), status="cancelled")
        clock.update(status="expired", remaining_seconds=0)
        # Reset graph progress to the start of this attempt. External game
        # state and sibling environment/scan runtimes are intentionally not rewound.
        for key, value in clock.get("snapshot", {}).items():
            self.state[key] = copy.deepcopy(value)
        target = clock["retry_node"]
        self.state["active_nodes"] = [target]
        self.state["countdown_retry"] = {"name": clock["name"], "node": target,
                                         "when": clock["retry_when"], "message": clock["failure_message"]}
        self.state["next_step"] = clock["failure_message"]
        self.state["next_choices"] = []
        self._event("countdown.expired", name=clock["name"], retry_node=target)
        self._checkpoint_snapshot("countdown-expired:" + clock["name"])
        self.save()
        self.reemit_current_objective()
        return True

    def _retry_countdown(self, signal: dict[str, Any], world: dict[str, Any]) -> bool:
        retry = self.state.get("countdown_retry")
        if not retry:
            return False
        context = {"signal": signal, "world": world, "variables": self.state["variables"],
                   "state": self.state, "node_elapsed_seconds": 0}
        if evaluate(retry["when"], context):
            self.state.pop("countdown_retry", None)
            self.state["next_step"] = ""
            self.state["next_choices"] = []
            self._event("countdown.retry", name=retry["name"], node=retry["node"])
            self._enter_nodes([retry["node"]])
            self.save()
            # Do not reuse the retry control on ordinary conditional edges.
            self._drain_immediate({"name": "countdown.retry", "source": "system", "data": {}}, world)
        return True

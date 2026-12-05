"""Permanent chapter unlocks, separate from resettable mission state."""
from __future__ import annotations
import copy
import json
from pathlib import Path
from .storage import atomic_write_json


def definitions(graph):
    path = graph.path.with_name('chapters.json')
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('graph_id') != graph.graph_id:
        raise ValueError('Chapter catalogue belongs to another graph')
    chapters = data.get('chapters', [])
    ids = set()
    for c in chapters:
        if c['id'] in ids or c['start'] not in graph.nodes or c['unlock_on'] not in graph.nodes:
            raise ValueError('Invalid chapter definition: ' + c['id'])
        ids.add(c['id'])
    return chapters


def read_unlocks(graph, runtime):
    path = runtime / ('chapter_unlocks_' + graph.graph_id + '.json')
    if not path.exists():
        return {'graph_id': graph.graph_id, 'unlocked': {}}
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('graph_id') != graph.graph_id or not isinstance(data.get('unlocked'), dict):
        raise ValueError('Invalid chapter unlock record; restore its backup')
    return data


def remember_unlocks(graph, runtime, state, entering=None):
    chapters = definitions(graph)
    if not chapters:
        return []
    data = read_unlocks(graph, runtime)
    seen = set(state.get('visits', {})) | set(state.get('completed_nodes', []))
    if entering:
        seen.add(entering)
    dirty = False
    from .mission_locations import destinations
    rows = destinations(graph.path, graph.graph_id, graph.nodes)
    for c in chapters:
        if c['unlock_on'] in seen and c['id'] not in data['unlocked']:
            variables = copy.deepcopy(state.get('variables', {}))
            # Later beta saves may contain future field state. It must not leak
            # backwards into earlier chapters. Authored retry nodes rearm it.
            variables.update(m3_fenrir_field='off', m3_skadi_sealed=False,
                             m3_final_race_active=False)
            variables.update(c.get('reset', {}))
            data['unlocked'][c['id']] = {'variables': variables}
            dirty = True
        if c['id'] in data['unlocked'] and 'locations' not in data['unlocked'][c['id']]:
            cutoff = state.get('entered_at', {}).get(c['unlock_on'])
            if entering == c['unlock_on']:
                known = seen
            elif cutoff:
                known = {n for n in seen if state.get('entered_at', {}).get(n, '9999') <= cutoff}
            else:
                known = {c['unlock_on'], c['start']}
            data['unlocked'][c['id']]['locations'] = [r['id'] for r in rows if known.intersection(r.get('unlock_on', []))]
            dirty = True
    if dirty:
        atomic_write_json(runtime / ('chapter_unlocks_' + graph.graph_id + '.json'), data)
    return [{**c} for c in chapters if c['id'] in data['unlocked']]


def restart_chapter(graph, runtime, chapter_id):
    # Caller holds the supervisor lock: no running input/audio workers.
    from .engine import GraphRuntime, utc_now
    from .runtime_reset import reset_graph_state
    state_path = runtime / ('state_' + graph.graph_id + '.json')
    old = json.loads(state_path.read_text(encoding='utf-8-sig')) if state_path.exists() else {}
    available = remember_unlocks(graph, runtime, old)
    chapter = next((c for c in available if c['id'] == chapter_id), None)
    if chapter is None:
        raise ValueError('This chapter has not been unlocked')
    snapshot = read_unlocks(graph, runtime)['unlocked'][chapter_id]
    variables = snapshot['variables']
    backups = reset_graph_state(runtime, graph.graph_id)
    try:
        engine = GraphRuntime(graph, state_path, runtime/'events.jsonl', runtime/'outbox.jsonl', printer=lambda _: None)
        engine.state['active_nodes'] = [chapter['start']]
        engine.state['entered_at'] = {chapter['start']: utc_now()}
        engine.state['variables'].update(copy.deepcopy(variables))
        atomic_write_json(runtime / ('location_unlocks_' + graph.graph_id + '.json'),
                          {'schema': 'mission.locations.v2', 'graph_id': graph.graph_id,
                           'unlocked': snapshot.get('locations', [])})
        engine.save()  # Empty visits: on-enter effects run at the live-location gate.
    except Exception:
        for backup in backups:
            original = backup.with_name(backup.name.split('_backup_')[0] + '.json')
            original.write_bytes(backup.read_bytes())
        raise
    return chapter

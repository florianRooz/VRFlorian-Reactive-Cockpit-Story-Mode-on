"""Schedule a one-shot cockpit assignment relative to an audio start."""
import hashlib
import math
import time
from .storage import atomic_write_json


class CockpitRewardScheduler:
    def __init__(self, install, audit):
        self.install, self.audit = install, audit
        self.pending = {}

    def schedule(self, command, audio_starts):
        payload = command['payload']
        if payload.get('action') != 'unlock_and_assign' or payload.get('package') != 'delorean':
            raise ValueError('Unknown cockpit reward')
        delay = float(payload.get('delay_seconds', 0))
        if not math.isfinite(delay) or not 0 <= delay <= 3600:
            raise ValueError('Invalid cockpit reward delay')
        layer = payload.get('audio_layer', 'dialogue')
        anchor = audio_starts.get(layer)
        if not anchor or anchor['asset'] != payload.get('audio_asset'):
            raise ValueError('Cockpit reward audio has not started')
        key = hashlib.sha256((str(command.get('at')) + str(command.get('graph_id'))
                              + str(command.get('node'))).encode()).hexdigest()
        self.pending[key] = (anchor['time'] + delay, layer, anchor, dict(payload))

    def poll(self, audio_starts, gate_open):
        if not gate_open:
            self.pending.clear()
            return
        for key, (due, layer, anchor, payload) in list(self.pending.items()):
            if audio_starts.get(layer) is not anchor:
                del self.pending[key]
                continue
            if time.monotonic() < due:
                continue
            del self.pending[key]
            request = {'action': 'unlock_and_assign', 'package': payload['package'],
                       'expires_at': time.time() + 10, 'id': key}
            try:
                atomic_write_json(self.install / 'runtime' / 'story_cockpit_requests' / (key + '.json'), request)
                self.audit('cockpit_reward_requested', package=payload['package'])
            except Exception as exc:
                self.audit('cockpit_reward_failed', error=str(exc))

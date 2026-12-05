"""Transient story thrust; never persisted or replayed after a restart."""
import math
import time
import uuid


def validate_timed_thrust(payload):
    if payload.get('action') == 'cancel_thrust':
        return
    jump = payload.get('action') == 'suit_jump'
    if jump and payload.get('direction', 'backward') not in ('forward', 'backward', 'outward'):
        raise ValueError('Suit jump direction must be forward, backward or outward')
    outward = jump and payload.get('direction') == 'outward'
    if outward:
        for field, limit in [('latitude', 90), ('longitude', 180)]:
            v = payload.get('center_' + field)
            if type(v) not in (int, float) or not -limit <= v <= limit:
                raise ValueError('Invalid center_' + field)
    if not jump and (payload.get('action') != 'timed_thrust' or payload.get('direction') != 'backward'):
        raise ValueError('Timed thrust requires action timed_thrust and direction backward')
    if payload.get('visual_cue') not in (None, 'deep_danger'):
        raise ValueError('visual_cue must be deep_danger when supplied')
    for field, low, high in [('delay_seconds', 0, 600), ('duration_seconds', .6 if jump else .02, (30 if outward else 3) if jump else 60)]:
        value = payload.get(field, 0 if field == 'delay_seconds' else (1.4 if jump else 15))
        if isinstance(value, bool):
            raise ValueError(field + ' must be numeric')
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError(field + ' must be numeric')
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f'{field} must be between {low} and {high}')

    if 'jump_seconds' in payload:
        value = payload['jump_seconds']
        if not jump or isinstance(value, bool):
            raise ValueError('jump_seconds requires suit_jump and a numeric duration')
        try:
            value = float(value)
        except (TypeError, ValueError):
            raise ValueError('jump_seconds must be numeric')
        duration = float(payload.get('duration_seconds', 1.4))
        if not math.isfinite(value) or not 0 <= value <= duration:
            raise ValueError('jump_seconds must be between zero and duration_seconds')


def jump_pulse_active(request, now, phase):
    deadline = request.get('jump_expires_at')
    return (deadline is None or now < deadline) and .12 <= phase < .32


class TimedThrust:
    def __init__(self):
        self.pending = None

    def cancel(self):
        self.pending = None

    def schedule(self, payload, world, now=None):
        validate_timed_thrust(payload)
        now = time.monotonic() if now is None else now
        # A new pulse replaces an older one; overlapping effects never add up.
        self.cancel()
        if payload.get('action') == 'cancel_thrust':
            return
        jump = payload.get('action') == 'suit_jump'
        if world.get('vehicle') not in (('on_foot',) if jump else ('ship', 'fighter')):
            return
        start = now + float(payload.get('delay_seconds', 0))
        self.pending = dict(key='story.thrust.' + uuid.uuid4().hex,
                            center=(payload.get('center_latitude'),payload.get('center_longitude')), jump=jump, direction=payload.get('direction','backward'),
                            vehicle=world['vehicle'], visual_cue=payload.get('visual_cue'), start=start,
                            jump_expires_at=(start + float(payload['jump_seconds'])) if 'jump_seconds' in payload else None,
                            end=start + float(payload.get('duration_seconds', 1.4 if jump else 15)))

    def request(self, world, enabled=True, now=None):
        now = time.monotonic() if now is None else now
        p = self.pending
        if not p:
            return None
        if not enabled or world.get('vehicle') != p['vehicle'] or now >= p['end']:
            self.cancel()
            return None
        if p['jump'] and now < p['start']:
            return None  # Leave ordinary wind alone throughout the preceding audio.
        return dict(key=p['key'], mode='timed_thrust', suit_jump=p['jump'], center=p['center'], direction=p['direction'],
                    jump_expires_at=p.get('jump_expires_at'), visual_cue=p.get('visual_cue'), starts_at=p['start'], expires_at=p['end'], vehicle=p['vehicle'], strength=100,
                    location={}, active_vehicles=[p['vehicle']])

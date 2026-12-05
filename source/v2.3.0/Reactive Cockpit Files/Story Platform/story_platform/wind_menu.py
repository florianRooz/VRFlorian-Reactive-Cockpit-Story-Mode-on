"""On-foot menu input pause for menus omitted from Elite's Status.json.

This tracks keyboard intent, not verified menu visibility. Escape is treated as
closing one of the watched menus; nested/controller/mouse-only flows need a live
check. Weather time is owned elsewhere and never changed here.
"""
from .wind_input import resolve_key


def menu_open_keys(folder):
    from .wind_bindings import read_active, choices
    roots, _ = read_active(folder)
    keys = set()
    for tag, fallback in [('HumanoidPrimaryInteractButton', 'E'), ('HumanoidItemWheelButton', 'Q')]:
        detected, _ = choices(roots['on_foot'], tag)
        keys.update(detected or [fallback])
    return keys


class OnFootMenuPause:
    def __init__(self, keys):
        self.vks = {resolve_key(key)[0] for key in keys}
        self.previous = set()
        self.paused = False
        self.resume_after = 0.0

    def update(self, api, on_foot, focused, now, modifier_held=False):
        watched = self.vks | {0x1B}  # Escape is a menu-close hint, not an emergency stop.
        down = {key for key in watched if api.pressed(key)}
        newly_down = down - self.previous
        self.previous = down
        if on_foot is False:
            self.paused = False
            self.resume_after = 0.0
            return ''
        if modifier_held or not focused or on_foot is None:
            return ''  # Keep a latched menu pause across focus/telemetry loss.
        if newly_down & self.vks:
            self.paused = True
            self.resume_after = 0.0
        elif 0x1B in newly_down:
            if self.paused:
                self.paused = False
                self.resume_after = now + 2.0
        if self.paused:
            return 'Wind paused: on-foot menu (Escape to close/resume)'
        if self.resume_after:
            if down:
                self.resume_after = now + 2.0
            if now < self.resume_after:
                return 'Wind resuming after menu'
            self.resume_after = 0.0
        return ''

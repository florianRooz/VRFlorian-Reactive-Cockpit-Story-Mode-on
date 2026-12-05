"""Ship, SRV and on-foot environment wind. Pure timings plus a guarded 50 Hz input worker."""
from __future__ import annotations
from .timed_thrust import jump_pulse_active
import copy
import json
import math
import os
import threading
import time
from datetime import datetime
from pathlib import Path
from .storage import append_jsonl
from .wind_input import WIND, WindowsInput, resolve_key

SIDE_PATTERN = tuple(WIND[:-1]) + ((WIND[-1][0], .25),)

def finite(value, label):
    if isinstance(value, bool): raise ValueError(label + ' must be a number')
    v = float(value)
    if not math.isfinite(v): raise ValueError(label + ' must be finite')
    return v

def validate_wind(layer):
    modes = layer.get('warning_vehicles', ['ship','fighter','srv','on_foot'])
    if not isinstance(modes,list) or any(m not in ('ship','fighter','srv','on_foot') for m in modes):
        raise ValueError('Advance audio vehicles must be ship, fighter, srv or on_foot')
    for key in ('strength', 'changed_strength'):
        v = finite(layer.get(key, 85), key)
        if not 40 <= v <= 100: raise ValueError(key + ' must be between 40 and 100')
    if not 0 <= finite(layer.get('wind_from', 270), 'Wind bearing') < 360:
        raise ValueError('Wind FROM bearing must be 0 to less than 360')
    if layer.get('mode', 'stable') not in ('stable', 'dynamic'):
        raise ValueError('Wind mode must be stable or dynamic')
    if layer.get('mode') == 'dynamic':
        interval = finite(layer.get('interval_minutes', 20), 'Interval') * 60
        duration = finite(layer.get('duration_minutes', 5), 'Duration') * 60
        if interval <= 20 or duration <= 0:
            raise ValueError('Interval must exceed 20 seconds; duration must be positive')
    v = finite(layer.get('warning_volume', 1), 'Warning volume')
    if not 0 <= v <= 1: raise ValueError('Warning volume must be 0 to 1')
    finite(layer.get('priority', 0), 'Priority')
    for key in ('normal_message', 'changed_message'):
        if key in layer and not isinstance(layer[key], str):
            raise ValueError(key + ' must be text')
    asset = layer.get('warning_asset', '')
    if not isinstance(asset, str): raise ValueError('Advance audio must be a relative asset path')
    if asset and (asset.startswith(('/', '\\')) or ':' in asset or '..' in asset.replace('\\', '/').split('/')):
        raise ValueError('Choose advance audio inside the story media folder')

def fore_timing(strength):
    """Exact v4 short/regular construction; 85 reproduces approved Strong."""
    f = finite(strength, 'Strength') / 100
    if not .4 <= f <= 1: raise ValueError('Strength must be 40 to 100')
    h = sum(a*.2 + f*(a*.5-a*.2) for a,g in WIND)/len(WIND)*.45
    g = sum(max(1.3,b*7) + f*(max(.55,b*3)-max(1.3,b*7)) for a,b in WIND)/len(WIND)*.45
    return h,g

def window_state(layer, anchor, now):
    if layer.get('mode', 'stable') == 'stable':
        return {'strength': float(layer.get('strength',85)), 'changed': False, 'remaining': None, 'warning_cycle': None}
    interval = float(layer.get('interval_minutes',20))*60
    duration = float(layer.get('duration_minutes',5))*60
    elapsed = max(0, now-anchor)
    period = interval + duration
    cycle = int(elapsed//period)
    phase = elapsed-cycle*period
    changed = phase >= interval
    remaining = period-phase if changed else interval-phase
    warning = cycle+1 if not changed and 0 < remaining <= 20 else None
    return {'strength': float(layer.get('changed_strength',85) if changed else layer.get('strength',85)),
            'changed': changed, 'remaining': remaining, 'warning_cycle': warning}

def wind_clue(layer, state, title):
    if state['remaining'] is None:
        return ''
    seconds = max(0, math.ceil(state['remaining']))
    timer = f'{seconds//60:02d}:{seconds%60:02d}'
    key = 'changed_message' if state['changed'] else 'normal_message'
    fallback = (f'{title}: Wind change ACTIVE — {{countdown}} remaining.' if state['changed']
                else f'{title}: Next wind change in {{countdown}}.')
    return layer.get(key, fallback).replace('{countdown}', timer)

class GustClock:
    def __init__(self, pattern): self.pattern=pattern; self.reset()
    def reset(self): self.start=None; self.index=0
    def sample(self, now):
        if self.start is None: self.start=now
        h,g=self.pattern[self.index]
        if now-self.start >= h+g:
            self.index=(self.index+1)%len(self.pattern);self.start=now;h,g=self.pattern[self.index]
        return now-self.start,h

def actions(bearing, heading, side_phase, side_hold, fore_phase, fore_hold):
    a=math.radians((bearing+180-heading)%360);right,forward=math.sin(a),math.cos(a)
    wanted=set()
    if abs(right)>.05 and side_phase<side_hold*abs(right): wanted.add('right' if right>0 else 'left')
    if abs(forward)>.05 and fore_phase<fore_hold*abs(forward): wanted.add('forward' if forward>0 else 'backward')
    return wanted

def wind_actions(strength, bearing, heading, side_phase, side_hold, fore_phase, fore_hold):
    # 100 is the original shared-clock Strong profile, not an interpolation point.
    if strength == 100:
        fore_phase, fore_hold = side_phase, side_hold
    return actions(bearing, heading, side_phase, side_hold, fore_phase, fore_hold)

def wind_control_mode(vehicle, surface_vessel_type=None):
    # Nomad occupies Elite's SRV slot but flies with ship/fighter thrusters.
    if vehicle == 'srv' and str(surface_vessel_type or '').casefold() == 'lander01':
        return 'flight'
    return vehicle if vehicle in ('on_foot', 'srv') else 'flight'


def telemetry_max_age(timed_thrust=False):
    # Normal-space Status is change-driven: observed idle cadence is 16–17s.
    # Keep the existing planetary policy; only story thrust gets a 30s window.
    return 30 if timed_thrust else 15


def status_guard(s, location, armed_at, now, active_vehicles=None, expected_vehicle=None, surface_vessel_type=None, timed_thrust=False):
    try:
        stamp=datetime.fromisoformat(s['timestamp'].replace('Z','+00:00')).timestamp()
        if s.get('event')!='Status' or stamp<=armed_at or not -2<=now-stamp<=telemetry_max_age(timed_thrust): return 'Waiting for fresh flight telemetry'
        f=int(s['Flags']);f2=int(s.get('Flags2',0))
        if not f2&1 and f&(1<<26) and f&((1<<24)|(1<<25)):return 'Waiting for vehicle handover'
        vehicle = 'on_foot' if f2&1 else 'fighter' if f&(1<<25) else 'srv' if f&(1<<26) else 'ship' if f&(1<<24) else None
        if expected_vehicle is not None and vehicle != expected_vehicle: return 'Waiting for vehicle handover'
        if active_vehicles is not None and vehicle not in active_vehicles: return 'Vehicle excluded by wind zone'
        nomad = vehicle == 'srv' and wind_control_mode(vehicle, surface_vessel_type) == 'flight'
        if nomad: vehicle = 'fighter'
        on_foot = vehicle == 'on_foot'
        ground = vehicle in ('on_foot','srv')
        if on_foot:
            if not f2&(1<<4) or f2&((1<<3)|(1<<13)|2|4):return 'On foot outside on a planet required'
        elif vehicle == 'srv':
            if not f&(1<<21):return 'SRV surface coordinates required'
            if f&((1<<12)|(1<<13)):return 'SRV handbrake or turret view'
        else:
            if (not timed_thrust and not f&(1<<21)) or vehicle is None or (f&(1<<26) and not nomad): return 'Ship or fighter on planetary surface required'
            if f&(1|2|(1<<4)|(1<<17)|(1<<30)) or f2&(1|2|4|(1<<12)|(1<<18)) or (f2&(1<<17) and vehicle != 'fighter'):
                return 'Flight state paused'
        gui_focus = int(s.get('GuiFocus',0 if ground else -1))
        cockpit_panel = vehicle in ('ship','fighter','srv') and gui_focus in (1,2,3,4)
        if gui_focus != 0 and not cockpit_panel:return 'Panel/map open'
        if timed_thrust:
            return '' if vehicle in ('ship','fighter') and not nomad else 'Ship or fighter required'
        if not location.get('body') or str(s.get('BodyName','')).casefold()!=str(location['body']).casefold():return 'Outside wind body'
        head=finite(s['Heading'],'Heading')
        lat=finite(s['Latitude'],'Latitude');lon=finite(s['Longitude'],'Longitude')
        if not (-180 if ground else 0)<=head<=360 or not -90<=lat<=90 or not -180<=lon<=180:return 'Invalid coordinates'
        # On-foot Status can omit altitude. Match the environment system's ground-location policy.
        if 'Altitude' in s or not ground:
            alt=finite(s['Altitude'],'Altitude')
            if location.get('min_altitude_m') is not None and alt<float(location['min_altitude_m']):return 'Below zone'
            if location.get('max_altitude_m') is not None and alt>float(location['max_altitude_m']):return 'Above zone'
        if 'latitude' in location and 'longitude' in location:
            rad=finite(s.get('PlanetRadius',location.get('body_radius_m',0)),'Planet radius')
            if rad<=0:return 'Planet radius unavailable'
            a,b=math.radians(lat),math.radians(float(location['latitude']))
            d=math.sin((b-a)/2)**2+math.cos(a)*math.cos(b)*math.sin(math.radians(float(location['longitude'])-lon)/2)**2
            dist=2*rad*math.asin(min(1,math.sqrt(max(0,d))))
            if dist>float(location['entry_radius_m']):return 'Outside wind radius'
        return ''
    except (KeyError,ValueError,TypeError,OverflowError):return 'Invalid flight telemetry'

def outward_course(center, status):
    a, b = map(math.radians, (center[0], finite(status['Latitude'], 'Latitude')))
    dl = math.radians(finite(status['Longitude'], 'Longitude') - center[1])
    east = math.cos(a) * math.sin(dl)
    north = math.sin(b)*math.cos(a)*math.cos(dl) - math.cos(b)*math.sin(a)
    if math.hypot(east,north) < 1e-10:
        raise ValueError('Undefined outward course')
    return math.degrees(math.atan2(east,north)) % 360

def radial_walk(course, heading):
    sector = int(((course-heading+22.5) % 360)//45)
    return set((('forward',),('forward','right'),('right',),('backward','right'),
                ('backward',),('backward','left'),('left',),('forward','left'))[sector])

class Output:
    def __init__(self, bindings, method, factory=WindowsInput):
        self.keys={k:factory(v,method) for k,v in bindings.items()};self.active=set();self.allow_shared=False
    def update(self, wanted):
        for k in sorted(self.active-wanted):self.keys[k].send(False);self.active.remove(k)
        for k in sorted(wanted-self.active):
            if not self.allow_shared and self.keys[k].key_busy():raise RuntimeError('Wind key already held; restart Story Mode after releasing it')
            self.active.add(k);self.keys[k].send(True)
    def release(self):
        errors=[]
        for k in list(self.active):
            try:self.keys[k].send(False);self.active.remove(k)
            except Exception as e:errors.append(str(e))
        if errors:raise RuntimeError('; '.join(errors))

class WindWorker:
    """Owns keys on one thread. Heartbeat expiry releases if runtime stalls."""
    def __init__(self, settings_path, status_path):
        self.settings_path=Path(settings_path);self.status_path=Path(status_path)
        self.lock=threading.Lock();self.request=None;self.heartbeat=0
        self.quit=threading.Event();self.thread=None;self.message='Wind disabled';self.active=False
        self.armed_at=time.time();self.failed=False
        self.cancelled_impulse=None
        self.last_impulse_report=None
        self.active_impulse=None
    def start(self):
        if os.name!='nt':return
        self.thread=threading.Thread(target=self._run,name='planetary-wind',daemon=True);self.thread.start()
    def publish(self, request):
        with self.lock:self.request=copy.deepcopy(request);self.heartbeat=time.monotonic()
    def close(self):
        self.quit.set()
        if self.thread:self.thread.join(timeout=3)
    def _trace_wind(self, req, reason, held=(), mode=None, keys=None):
        # Record transitions only; never record unrelated keyboard activity.
        previous = getattr(self, '_wind_trace_state', None)
        try:
            if not req or req.get('mode') == 'timed_thrust':
                if not previous: return
                state = None
                row = {'zone': previous[0], 'status': 'Wind request ended'}
            else:
                directions = tuple(sorted(held))
                state = (req.get('key'), reason, directions, mode)
                if state == previous: return
                row = {'zone': state[0], 'status': reason, 'vehicle': req.get('vehicle'),
                       'controls': mode, 'held': directions,
                       'bindings': {k: keys[k] for k in directions} if keys else {},
                       'strength': req.get('strength'), 'fraction': req.get('radial_fraction'),
                       'wind_from': req.get('wind_from')}
            self._wind_trace_state = state
            append_jsonl(self.settings_path.parent/'runtime'/'wind_input_events.jsonl',
                         dict(at=datetime.now().astimezone().isoformat(), **row))
        except Exception:
            pass  # Tracing must never interfere with input or release.

    def _report_impulse(self, request, active, reason):
        self.active_impulse=dict(request) if active and request and request.get('mode')=='timed_thrust' else None
        key=request.get('key') if request and request.get('mode')=='timed_thrust' else None
        if key is None and self.last_impulse_report is None:return
        report=(key,active,reason)
        if report==self.last_impulse_report:return
        previous=self.last_impulse_report
        self.last_impulse_report=report if key else None
        try:
            append_jsonl(self.settings_path.parent/'runtime'/'thrust_events.jsonl', {
                'at':datetime.now().astimezone().isoformat(),
                'key':key or (previous[0] if previous else None),
                'active':active,'reason':reason,
            })
        except OSError:
            pass  # Diagnostics must never prevent key release.

    def _run(self):
        out=None
        jump_started=None
        course_key=None;course=None
        jump_binding_source=None
        try:
            from .wind_bindings import inspect, default_folder, binding_settings
            groups=None;method=None;output_mode=None;binding_ready=False
            next_binding_check=0
            side=GustClock(SIDE_PATTERN);fore=GustClock((fore_timing(85),));last=None;resume_at=time.monotonic()+10
            while not self.quit.wait(.02):
                now=time.monotonic()
                with self.lock:req=copy.deepcopy(self.request);heartbeat=self.heartbeat
                reason=''
                impulse=bool(req and req.get('mode')=='timed_thrust')
                if now>=next_binding_check:
                    next_binding_check=now+2
                    settings=binding_settings(self.settings_path)
                    problem=''
                    checked=None
                    if settings.get('enabled') is not True:
                        problem='Wind disabled or settings unavailable; waiting for enabled settings'
                    else:
                        folder=settings.get('bindings_folder') or default_folder()
                        checked=inspect(folder,self.settings_path)
                        if not checked['confirmed']:
                            problem='Wind paused: '+(checked.get('confirmation_reason') or '; '.join(checked.get('errors',[])) or 'confirm keybinds in the launcher')
                    if problem:
                        if out:out.release()
                        binding_ready=False;self.active=False;self.message=problem
                        side.reset();fore.reset();last=None
                    else:
                        new_groups=checked['bindings_by_vehicle']
                        jump_binding_source=(checked.get('sources') or {}).get('on_foot')
                        for group in new_groups.values():validate_bindings(group)
                        new_method=settings.get('method','scan')
                        if new_method not in ('scan','legacy'):raise ValueError('Choose scan or legacy')
                        if out is None or new_groups!=groups or new_method!=method:
                            if out:out.release()
                            groups=copy.deepcopy(new_groups);method=new_method;output_mode='flight'
                            out=Output(groups[output_mode],method);out.allow_shared=True
                            api=next(iter(out.keys.values()));last=None
                            resume_at=max(resume_at,now+2)
                        if not binding_ready:
                            resume_at=max(resume_at,now+2)
                            side.reset();fore.reset();last=None
                        binding_ready=True
                if not binding_ready:
                    self._trace_wind(req,self.message)
                    if impulse:
                        self.cancelled_impulse=req['key']
                        self._report_impulse(req,False,self.message)
                    continue
                focused=api.focused()
                s=None
                jump=bool(impulse and req.get('suit_jump'))
                radial=jump and req.get('direction')=='outward'
                if not impulse or jump:
                    try:
                        s=json.loads(self.status_path.read_text(encoding='utf-8-sig'))
                    except (OSError,ValueError,TypeError):
                        pass
                modifier_held=(api.modifiers() if not radial and (not req or req.get('vehicle') not in ('ship','fighter','srv'))
                               else any(api.pressed(vk) for vk in (0x11,0x12,0x5B,0x5C)))
                if not focused or modifier_held:
                    reason='Paused: Elite focus/modifier';resume_at=now+(.1 if impulse and focused else 2)
                elif now<resume_at and not radial:reason='Wind arming'
                elif now-heartbeat>1.5 or not req:reason='No active wind zone'
                elif impulse and (now>=req['expires_at'] or req['key']==self.cancelled_impulse):reason='Timed thrust ended'
                elif radial and (not isinstance(s,dict) or s.get('event')!='Status' or type(s.get('Flags2')) is not int):
                    reason='Suit shove waiting for readable Status'
                elif jump and (not s or s.get('event')!='Status' or not int(s.get('Flags2',0))&1 or int(s.get('GuiFocus',0))!=0):reason='Suit jump requires on foot with no panel open'
                elif req.get('paused_by'):reason='Wind sheltered by: '+', '.join(req['paused_by'])
                elif not impulse:
                    try:
                        if s is None:raise ValueError('Status unavailable')
                        if not -2<=time.time()-self.status_path.stat().st_mtime<=telemetry_max_age(impulse):reason='Stale Status file'
                        else:reason=status_guard(s,req['location'],self.armed_at,time.time(),req.get('active_vehicles'),req.get('vehicle'),req.get('surface_vessel_type'),timed_thrust=impulse)
                    except (OSError,ValueError):reason='Waiting for Status file'
                if radial and not reason:
                    try:
                        heading=finite(s['Heading'],'Heading')
                        if course_key != req['key']:
                            course=outward_course(req['center'],s)
                            course_key=req['key']
                    except (KeyError, TypeError, ValueError, OverflowError):
                        reason='Suit shove needs surface coordinates and heading'
                if not reason and impulse and now<req.get('starts_at',0):reason='Timed thrust waiting'
                if reason:
                    if impulse and reason != 'Suit shove waiting for readable Status' and (not focused or (reason not in ('Wind arming','Timed thrust waiting','Paused: Elite focus/modifier')) or self.active):
                        self.cancelled_impulse=req['key']
                    out.release();side.reset();fore.reset();self.active=False;self.message=reason;last=None
                    self._trace_wind(req, ("Elite not foreground" if not focused else "Modifier held") if reason=="Paused: Elite focus/modifier" else reason)
                    self._report_impulse(req,False,reason)
                    continue
                mode=wind_control_mode(req.get('vehicle'),req.get('surface_vessel_type'))
                if jump:mode='suit_jump.'+req['key']
                if mode!=output_mode or (jump and last is None):
                    out.release()
                    if jump:
                        from .wind_bindings import choices
                        from xml.etree import ElementTree as ET
                        try:
                            root=ET.parse(jump_binding_source).getroot() if jump_binding_source else None
                            keys=[] if root is None else [k for tag in ('HumanoidJumpButton','HumanoidJump') for k in choices(root,tag)[0] if k not in groups['on_foot'].values()]
                        except (OSError, ET.ParseError, ValueError):
                            keys=[]
                        if not keys:
                            self.cancelled_impulse=req['key']
                            self.active=False; self.message='Suit jump needs a separate keyboard Jump binding in Elite'
                            self._report_impulse(req,False,self.message)
                            last=None
                            continue
                        out=Output(dict(groups['on_foot'],jump=keys[0]),method)
                    else:
                        out=Output(groups[mode],method)
                    out.allow_shared=True;output_mode=mode
                    api=next(iter(out.keys.values()));last=None
                identity=(req['key'],req['strength'],mode)
                if identity!=last:
                    out.release();fore=GustClock((fore_timing(req['strength']),))
                    if last is None or last[0]!=identity[0]:side.reset()
                    last=identity
                    if jump:jump_started=now
                sp,sh=side.sample(now)
                # Original Strong test used one shared irregular clock for all axes.
                fp,fh=(sp,sh) if req['strength'] == 100 else fore.sample(now)
                if 'radial_fraction' in req:
                    sh*=req['radial_fraction'];fh*=req['radial_fraction']
                if jump:
                    wanted=radial_walk(course,heading) if radial else {req['direction']}
                    phase=(now-jump_started)%1.0 if radial else now-jump_started
                    if jump_pulse_active(req,now,phase):wanted.add('jump')
                    out.update(wanted)
                elif req['key'] in ('fenrir_spire_sealed.repulsion','skadi_temporal_seal.capture') and not impulse and 'radial_fraction' in req:
                    out.update(radial_walk(req['wind_from']+180,float(s['Heading'])))
                else:out.update({'backward'} if impulse else wind_actions(req['strength'],req['wind_from'],float(s['Heading']) % 360,sp,sh,fp,fh))
                self._trace_wind(req,'Output updated',out.active,mode,groups.get(mode))
                self.active=True;self.message='Active: '+req['key']
                self._report_impulse(req,True,'Suit jump active' if jump else 'Holding backward thrust' if impulse else 'Planetary wind')
        except FileNotFoundError:self.message='Wind disabled: run WIND SETTINGS first'
        except Exception as exc:self.failed=True;self.message='Wind stopped: '+str(exc);print('[WIND]',self.message,flush=True)
        finally:
            if self.failed: self._trace_wind(self.request,self.message)
            self._trace_wind(None,'Worker stopped')
            self._report_impulse(None,False,'Worker stopped')
            self.active=False
            if out:
                for _ in range(3):
                    try:out.release();break
                    except Exception as exc:print('[WIND] Release failed:',exc,flush=True);time.sleep(.02)

def validate_bindings(bindings):
    if not isinstance(bindings,dict) or set(bindings)!={'left','right','forward','backward'}:raise ValueError('Four thrust bindings required')
    for key in bindings.values():
        if not isinstance(key,str):raise ValueError('Keyboard binding must be text')
        resolve_key(key)
    if len(set(bindings.values()))!=4:raise ValueError('Each thrust direction needs a different key')

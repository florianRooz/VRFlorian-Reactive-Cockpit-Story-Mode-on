"""Opt-in surface-centred sphere and horizontal radial game wind."""
import math

def distance(fence, loc):
    try:
        r=float(fence['body_radius_m'])
        h=float(loc['altitude']) if loc.get('altitude') is not None else 0.
        a,b=map(math.radians,(float(fence['latitude']),float(loc['latitude'])))
        dl=math.radians(float(loc['longitude'])-float(fence['longitude']))
        v=math.sin((a-b)/2)**2+math.cos(a)*math.cos(b)*math.sin(dl/2)**2
        if not all(map(math.isfinite,(a,b,dl,h,r))) or r<=0 or r+h<=0:return None
        return math.sqrt(h*h+4*r*(r+h)*max(0,min(1,v)))
    except (ValueError, KeyError, TypeError, OverflowError):return None

def from_bearing(rule, loc, outward):
    a,b=map(math.radians,(float(rule['latitude']),float(loc['latitude'])))
    dl=math.radians(float(loc['longitude'])-float(rule['longitude']))
    east=math.cos(a)*math.sin(dl)
    north=math.sin(b)*math.cos(a)*math.cos(dl)-math.cos(b)*math.sin(a)
    if math.hypot(east,north)<1e-10:return None
    return (math.degrees(math.atan2(east,north))+(180 if outward else 0))%360

def fraction(cfg, elapsed):
    start=float(cfg['initial']);end=float(cfg['target']);sec=float(cfg.get('seconds',0))
    return max(0,min(1,start+(end-start)*(min(1,max(0,elapsed/sec)) if sec>0 else 1)))

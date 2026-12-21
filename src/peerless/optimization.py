"""Optional helper gates. Same-host, held-out, fully metered trials are required before enabling a class."""
from pathlib import Path
import json, math
from .evidence import BASE,Refused
# lean_framing: reviewer CLIs that get a short constant system prompt instead of their long built-in
# one (measured on planted bugs, December 2026). Measured with the same findings: Codex -47 % and Claude -47 % input.
# Antigravity has no such option.
LEAN=('codex','claude')
DEFAULT={'reader':True,'planner':False,'compression':False,'image_detail':'original','idle_warming':False,'lean_framing':['codex','claude']}
def settings(file=None):
    path=file or BASE/'optimizations.json'
    obj=DEFAULT|json.loads(path.read_text()) if path.exists() else DEFAULT.copy()
    if set(obj)!=set(DEFAULT) or any(type(obj[k])!=type(DEFAULT[k]) for k in obj) or obj['idle_warming'] or obj['image_detail'] not in ('original','text_only') or not set(obj['lean_framing'])<=set(LEAN):raise Refused('invalid helper controls')
    return obj

def enabled(feature,host,domain,mode,rows=None):
    if feature not in ('planner','compression'):return False
    if rows is None:
        if not settings()[feature]:return False
        f=BASE/'helper-trials.json'
        if not f.is_file() or f.is_symlink() or f.stat().st_mode & 0o077:return False
        rows=json.loads(f.read_text())
    matching=[x for x in rows if (x['feature'],x['host'],x['domain'],x['mode'])==(feature,host,domain,mode)]
    if len({x['snapshot'] for x in matching})<3:return False
    for x in matching:
        if x.get('measured') is not True or x.get('held_out') is not True or x.get('same_question') is not True:return False
        if x.get('same_coverage') is not True or x.get('critical_misses')!=0 or x['verified_after']<x['verified_before'] or x['false_after']>x['false_before']:return False
        if not x['pools'] or not any(a<b for a,b in x['pools'].values()):return False
        if any(not 0<=a<=b or not math.isfinite(b) for a,b in x['pools'].values()):return False
    return True

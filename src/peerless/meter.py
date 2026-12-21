"""Local SQLite reservations. Never convert across providers or assume a subscription quota."""
import json, time, uuid, math
from pathlib import Path
from .evidence import PROVIDERS,BASE,Refused

DEFAULTS=Path(__file__).parent/'data'/'limits.json'
def settings(path=None):
    f=path or BASE/'budget.json'
    data=json.loads((f if f.exists() else DEFAULTS).read_text())
    defaults=json.loads(DEFAULTS.read_text())
    if set(data)!=set(defaults) or any(set(data[k])!=set(defaults[k]) for k in defaults):raise Refused('budget schema')
    number=lambda v:type(v) in (float,int) and math.isfinite(v) and v>=0
    for k,values in data['envelopes'].items():
        if len(values)!=3 or any(type(n)!=int or not 0<=n<=cap for n,cap in zip(values,(16000,1500,defaults['envelopes'][k][2]))):raise Refused('invalid envelope')
        if k!='local' and not all(values):raise Refused('empty envelope')
    for p in PROVIDERS:
        item=data['rates'][p]
        if set(item)!=set(defaults['rates'][p]) or item['speed']!='Standard':raise Refused('invalid rate metadata')
        for rate in item['models'].values():
            if len(rate)!=3 or not all(number(k) for k in rate):raise Refused('invalid rate')
        if set(data['limits'][p])!={'day','job'}:raise Refused('expected job and day budgets')
        for values in data['limits'][p].values():
            if len(values)!=3 or any(type(v)!=int or v<0 for v in values[:2]) or values[2]!=None and not number(values[2]):raise Refused('invalid limit')
    return data

def price(table,p,model,uncached,cached,output):
    rates=table['rates'][p]['models'].get(model)
    if not rates or None in (uncached,cached,output):return None
    return round(sum(v*r for v,r in zip((uncached,cached,output),rates))/1_000_000,9)

def tokens(p,u):
    n=u.get('input_tokens',u.get('prompt_tokens'))
    out=u.get('output_tokens',u.get('completion_tokens'))
    cache=u.get('cached_input_tokens',u.get('cache_read_input_tokens',u.get('cache_read_tokens')))
    write=u.get('cache_creation_input_tokens',u.get('cache_write_input_tokens'))
    if p=='antigravity':
        # agy reports cache_read_tokens independently. Native total equals input plus output.
        total=n
        raw=n if u.get('total_tokens')==((n or 0)+(out or 0)) else None
    elif p=='claude':
        total=n+(cache or 0)+(write or 0) if n is not None else None
        raw=n
    else:
        total=n
        raw=n-(cache or 0) if n is not None else None
    if raw is not None and raw<0:return {}
    return dict(uncached=raw,cache_read=cache,cache_write=write,input_total=total,output=out,native_total=u.get('total_tokens'),
                reasoning_subset=u.get('reasoning_output_tokens',u.get('thinking_tokens')),tool_overhead=None,other_charges=None)

def forecast(table,plans,reader,direct,focused,out):
    """A speculative read must win in its own credit pool, with no cross-provider netting."""
    by={}
    def add(c,n,o,k):
        p=c['provider'];r=by.setdefault(p,dict(direct=0,assisted=0))
        charge=price(table,p,c.get('model'),n,0,o)
        r[k]=None if charge is None or r[k] is None else round(r[k]+charge,9)
    for c in plans:add(c,direct,out,'direct');add(c,focused,out,'assisted')
    if reader:add(reader,direct,500,'assisted')
    win=bool(reader and not reader.get('blocked') and focused<direct and by and all(None not in x.values() and x['assisted']<=x['direct'] for x in by.values()) and any(x['assisted']<x['direct'] for x in by.values()))
    return dict(estimated_standard_credits=by,compression_pays=win,assumption='uncached, excludes unknown overhead')

def init(db):
    db.execute('CREATE TABLE IF NOT EXISTS allowance(id TEXT PRIMARY KEY, project TEXT, family TEXT, day TEXT, provider TEXT, status TEXT, calls INTEGER, tokens INTEGER, credits REAL, updated REAL)')
    db.execute("DELETE FROM allowance WHERE updated<?",(time.time()-31*86400,))
    db.execute("UPDATE allowance SET status='uncertain' WHERE status='reserved' AND updated<?",(time.time()-900,))

def day():return time.strftime('%Y-%m-%d')
def reserve(store,project,family,p,model,inp,out,table):
    key=uuid.uuid4().hex
    # Include a buffer for client framing and reasoning in the scheduling estimate.
    overhead={'codex':10000,'claude':6000,'antigravity':14000}[p]
    reasoning=6000
    estimate=inp+out+overhead+reasoning
    cost=price(table,p,model,inp+overhead,0,out+reasoning)
    with store.db() as db:
        for field,value in [('day',day()),('family',family)]:
            lim=table['limits'][p]['day' if field=='day' else 'job']
            row=db.execute('SELECT coalesce(sum(calls),0),coalesce(sum(tokens),0),coalesce(sum(credits),0),count(*)-count(credits) FROM allowance WHERE provider=? AND '+field+'=? AND calls>0',(p,value)).fetchone()
            if row[0]+1>lim[0] or row[1]+estimate>lim[1]:raise Refused(p+' '+field+' call or token reservation denied')
            if lim[2] is not None and (cost is None or row[3] or row[2]+cost>lim[2]):raise Refused(p+' '+field+' credit limit or rate unavailable')
        db.execute('INSERT INTO allowance VALUES(?,?,?,?,?,?,?,?,?,?)',(key,project,family,day(),p,'reserved',1,estimate,cost,time.time()))
    return dict(id=key,reserved_tokens=estimate,forecast_credits=cost)
def reconcile(store,hold,p,model,meta,table):
    t=tokens(p,meta.get('usage',{}));n=t.get('input_total');o=t.get('output')
    cost=price(table,p,model,t.get('uncached'),t.get('cache_read') or 0,o) if not meta.get('identity_conflict') else None
    status='uncertain'
    count=1;total=hold['reserved_tokens'];charge=hold['forecast_credits']
    if n is not None and o is not None:
        total=n+o
        if cost is not None:charge=cost
        status='metered'
    elif not meta.get('pid') and meta.get('status','').startswith(('blocked:','disabled by user','context limit')):
        status='not launched';count=0;total=0;charge=0
    with store.db() as db:
        if db.execute("UPDATE allowance SET status=?,calls=?,tokens=?,credits=?,updated=? WHERE id=? AND status='reserved'",(status,count,total,charge,time.time(),hold['id'])).rowcount!=1:raise Refused('already reconciled or expired reservation')
    return dict(state=status,components=t,estimated_credits=cost,actual_credits=None,rate_source=table['rates'][p]['source'],
                basis='standard dispatch estimate, actual rate unknown' if cost is not None else 'unknown',held_tokens=total,held_credits=charge)

def totals(store,project=None):
    with store.db() as db:
        where,args=('project=?',(project,)) if project else ('day=?',(day(),))
        data=db.execute("SELECT provider,sum(calls),sum(tokens),sum(credits),sum(CASE WHEN status IN ('reserved','uncertain') THEN 1 ELSE 0 END),sum(CASE WHEN credits IS NULL THEN 1 ELSE 0 END) FROM allowance WHERE "+where+" GROUP BY provider",args).fetchall()
    return {p:dict(calls=n,tokens_or_reservations=t,estimated_or_reserved_credits=round(c,9) if not unknown and c is not None else None,unsettled=u) for p,n,t,c,u,unknown in data}

def choose_single(store,providers,domain,plans,table,project):
    """Pick one reviewer. Results come from this project only; the shared part is the daily quota counter."""
    pressure=totals(store)
    score={}
    with store.db() as db:
        rows=db.execute("SELECT data FROM jobs WHERE project=? AND phase IN ('partial','complete','blocked') ORDER BY updated DESC LIMIT 120",(project,)).fetchall()
    for p in providers:
        if plans[p].get('blocked'):continue
        day_limit=table['limits'][p]['day']
        v=pressure.get(p,{})
        load=max(v.get('calls',0)/max(1,day_limit[0]),v.get('tokens_or_reservations',0)/max(1,day_limit[1]))
        if day_limit[2]!=None:load=max(load,(v.get('estimated_or_reserved_credits') or 0)/max(0.00001,day_limit[2]))
        outcomes=[]
        for row in rows:
            j=json.loads(row[0])
            if j.get('routing',{}).get('domain')!=domain or not j.get('decisions'):continue
            if not any(a.get('dispatched_model')==plans[p]['model'] and a.get('status')=='ok' for a in j['calls']):continue
            found={(f['path'],f['line']) for f in j['rounds'][0].get(p,{}).get('findings',[])}
            outcomes.append(all((d['source'],d['line']) in found for d in j['decisions']))
        score[p]=(int(load>=1),sum(not x for x in outcomes)>0,load,-sum(outcomes)/max(1,len(outcomes)),providers.index(p))
    return (min(score,key=score.get) if score else providers[0]),('measured static-check coverage and daily pressure' if any(row[3] or row[1] for row in score.values()) else 'starting policy and observed allowance pressure')

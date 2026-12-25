"""Deterministic routing. The host task and trusted user configuration alone select routes."""
import json, re
from collections import Counter
from pathlib import Path
from .evidence import BASE, PROVIDERS, Refused
from .registry import ORDER, VALID

MODES=('quick','standard','deep','council')
STAGES={'quick':('independent',),'standard':('independent','challenge'),
        'deep':('independent','challenge','resolution'),
        'council':('independent','challenge','resolution','solution_check')}
PRESETS=Path(__file__).parent/'data'/'presets.json'
COUNCIL=re.compile(r'\b(?:quant(?:itative)? finance|quant(?:itative)? trading|trading (?:algorithms?|strateg\w*|systems?|bots?)|algorithmic trading|statistical (?:validation|inference)|mathematical proofs?|prove (?:that|this|the)|theorem|research methodolog\w*|critical (?:code |security )?review|major (?:implementation|architecture) decisions?|high[- ]stakes|safety[- ]critical)\b',re.I)
DEEP=re.compile(r'\b(?:architectur\w*|complex (?:debugging|bug|failure|incident|investigation)|root cause|race condition|deadlock|debug.*(?:intermittent|production)|security (?:review|audit)|backtest\w*|look.?ahead bias|benchmark fairness|portfolio|options pricing|quantitative|statistic\w*|proofs?|implementation (?:plan|decision)|debate|adversarial|challenge (?:my|our) assumptions)\b',re.I)
QUICK=re.compile(r'\b(?:explain|what (?:does|is)|simple (?:question|explanation|change)|minor (?:edit|change|fix)|small (?:fix|change|edit)|typos?|spelling|rename|formatting|one[- ]liner|briefly summarize)\b',re.I)
OVERRIDE=re.compile(r'\b(?:use|in|run|choose|select|do)\s+(?:a\s+|the\s+)?(quick|standard|deep|council)\b|\b(quick|standard|deep|council)\s+(?:mode|review|pass|dive)\b|^\s*(quick|standard|deep|council)\s*[:,-]|\bmode\s*[:=]\s*(quick|standard|deep|council)\b',re.I)

def route(task,mode='auto',quant=False):
    mode=mode.lower()
    if mode in MODES:return mode,'explicit'
    if mode!='auto':raise Refused('mode must be auto, quick, standard, deep or council')
    matches={v.lower() for groups in OVERRIDE.findall(task) for v in groups if v}
    if len(matches)>1:raise Refused('conflicting review modes')
    if matches:return matches.pop(),'task override'
    if math_part(task):return 'deep','difficult math'
    if quant or COUNCIL.search(task):return 'council','high-impact task'
    if DEEP.search(task):return 'deep','complex investigation'
    if QUICK.search(task):return 'quick','simple task'
    return 'standard','ordinary development'

SAFE=('low','medium','high','xhigh')
KNOWN={
    'codex':set(SAFE)|{'minimal','none','max','ultra','persistent'},
    'claude':set(SAFE)|{'max'},
    'antigravity':set(SAFE)|{'max'},
}
DEFAULT_TARGETS=dict(quick='medium',standard='medium',deep='high',council='high')
# Model tiers come from data/models.json (+ <install>/models.json overrides); nothing is hard-coded here.
from .evidence import model_table
_T=model_table()
def _claude(alias):return re.compile(re.escape(alias) if alias.startswith('claude-') else r'claude-'+re.escape(alias)+r'-[0-9]+(?:-[0-9]+)*')
OPUS=_claude(_T['claude']['complex'])
FABLE=_claude(_T['claude']['math'])
MATH_ALIAS=_T['claude']['math']
GEMINI_PREFIX=_T['antigravity']['prefix']
VERSION=r'(?:-(\d+(?:[.-]\d+)*))?'
def number(text):return tuple(int(x) for x in re.findall(r'\d+',text or '') if len(x)<5)          # a date in a name is not a version
def _codex(name):return re.compile(re.escape(name) if '-' in name else r'gpt-(\d+(?:\.\d+)*)-'+re.escape(name))
def _gemini(name):return re.compile((re.escape(name)+'()' if name.startswith('gemini-') else re.escape(GEMINI_PREFIX)+VERSION+'-'+re.escape(name))+r'-(low|medium|high|xhigh)')
MATH=re.compile(r'\b(?:prove|derive|establish|bound|verify|demonstrate|evaluate|derive a proof of|analyze|show that|construct|justify|proof of|prove or disprove)\b.{0,320}\b(?:estimator|unbiased(?:ness)?|convergence|asymptotic\w*|theorem|martingale|concentration|probabilit\w*|inequality|invariance|integrability|consistency of|statistical (?:test|dependence)|dependence|covariance|variance bound|likelihood|confidence interval|distribution|eigenvalue\w*|positive definite|convexity|continuity|differentiability|sample complexity|tail bound|central limit|lemma|almost surely|uniformly|compactness|stochastic|hypothesis test|finite.sample)\b',re.I|re.S)
NONMATH=re.compile(r'\b(?:implement\w*|code|coding|script|refactor\w*|API|UI|architecture|function|bug|debug\w*|story|storyboard|creative|poem|essay|narrat\w*|rewrite|dialogue|novel|spreadsheet|dashboard|frontend|backend|class|module|deploy\w*|repository|Python|JavaScript|formatting|SQL|typescript|song|copywriting|blog|fiction|joke|video|screenplay|unit tests?)\b|\w+\.(?:py|js|ts|rs|java|go|cpp)\b|```',re.I)
TRIVIAL=re.compile(r'\b(?:simple arithmetic|elementary arithmetic|coin flip|fair dice|single die|single coin|one roll|basic arithmetic)\b',re.I)
FORBIDDEN=re.compile(r'\b(?:use|set|force|enable|request|run|at|with|effort(?:\s+level)?)\s*[:=]?\s*(?:the\s+)?(?:max(?:imum)?(?:\s+(?:effort|reasoning))?|ultra(?:code)?|persistent|auto[- ]?escalation)\b|\b(?:ultracode|ultrathink|max effort|maximum reasoning)\b',re.I)

def difficult(question):
    return bool(0<len(question)<=1500 and MATH.search(question) and not NONMATH.search(question) and not TRIVIAL.search(question))

def math_part(task):
    """Only user task clauses qualify. No filesystem, project name or peer reply is a routing signal."""
    if difficult(task):return task
    if not NONMATH.search(task):return ''
    parts=re.split(r'(?:[;\n]|(?<=\.)\s+|,\s+|\s+(?:and|then|also|but)\s+)(?=(?:then |also )?(?:prove|derive|evaluate|show that|establish|verify|bound|analyze)\b)|[;\n]|(?<=\.)\s+|\s+and\s+(?=(?:implement|review|refactor|write|design|fix)\b)',task,flags=re.I)
    return next((x.strip() for x in parts if difficult(x.strip())),'')

def check_task(task):
    if FORBIDDEN.search(task):raise Refused('unsupported escalation requested, Extra High is the hard ceiling')

def safe_level(value):
    if value not in SAFE:raise Refused('unknown effort or above Extra High')
    return value

def lower(a,b):
    return min(safe_level(a),safe_level(b),key=SAFE.index)

def settings(path=None):
    f=path or BASE/'routing.json'
    data=json.loads((f if f.exists() else PRESETS).read_text())
    if not isinstance(data,dict) or set(data)!={'ceiling','targets','codex_fallback'} or data['ceiling']!='xhigh':
        raise Refused('invalid section 4A configuration')
    if data['targets']!=DEFAULT_TARGETS:raise Refused('contradictory effort targets')
    alt=data['codex_fallback']
    if alt is not None:raise Refused('section 4B requires the specified Codex model')
    return data

def overrides(values):
    if not isinstance(values,dict) or any(k not in PROVIDERS or not isinstance(v,str) or not VALID.fullmatch(v) for k,v in values.items()):
        raise Refused('expected provider names and model or effort identifiers')
    return values

TIERS=('reading','bounded','complex')
CODEX={k:_T['codex'][k] for k in TIERS}
CLAUDE={k:(_T['claude'][k],_claude(_T['claude'][k])) for k in TIERS}
GEMINI={k:_T['antigravity'][k] for k in TIERS}
GEMINI_ELSE={k:_T['antigravity'].get(k+'_else') for k in TIERS}
GEMINI_NAMES=list(dict.fromkeys(x for x in (*GEMINI.values(),*GEMINI_ELSE.values()) if x))

def check_overrides(models,efforts,task):
    overrides(models);overrides(efforts)
    for value in efforts.values():safe_level(value)
    for p,name in models.items():
        if p=='codex' and not any(_codex(x).fullmatch(name) for x in CODEX.values()):raise Refused(f'unsupported Codex preference: {name}. Peerless uses '+', '.join(dict.fromkeys(CODEX.values()))+'. To use another one, name it in ~/.peerless/models.json')
        if p=='antigravity' and not any(_gemini(x).fullmatch(name) for x in GEMINI_NAMES):raise Refused(f'invalid Gemini selection: {name}. Peerless uses '+', '.join(GEMINI_NAMES)+' with -low, -medium, -high or -xhigh. To use another one, name it in ~/.peerless/models.json')
        if p=='claude' and not (any(x.fullmatch(name) for _,x in CLAUDE.values()) or FABLE.fullmatch(name) and difficult(task)):raise Refused(f'disallowed Claude selection: {name}. Peerless uses '+', '.join(dict.fromkeys(a for a,_ in CLAUDE.values()))+'. To use another one, name it in ~/.peerless/models.json')

def work(mode,task,tier=None):
    if tier is not None:
        if tier not in CODEX:raise Refused('unknown work tier')
        return tier
    return 'complex' if mode in ('deep','council') or math_part(task) or DEEP.search(task) or COUNCIL.search(task) else 'bounded'

def target(mode,task,phase='independent',disputed=False,policy=None,tier=None):
    tier=work(mode,task,tier)
    if phase=='planning':return 'low'
    if tier=='reading':return 'medium' if re.search('ambiguous extraction|conflicting definitions',task,re.I) else 'low'
    if phase in ('solution_check','synthesis'):return 'high' if tier=='complex' else 'medium'
    if phase=='independent' and difficult(task):return 'xhigh'
    if phase=='independent' and mode in ('deep','council') and re.search(r'\b(?:hard subproblem|difficult (?:proof|derivation|problem)|complex debugging|intractable|challenging proof)\b',task,re.I):return 'xhigh'
    if disputed and phase in ('challenge','resolution') and tier=='complex':return 'xhigh'
    return 'high' if tier=='complex' else 'medium'

def resolve(p,entry,model,limit):
    safe_level(limit)
    if entry.get('error'):raise Refused(entry['error'])
    item=entry['models'].get(model)
    if not item or item.get('id')!=model:raise Refused('model absent from authenticated catalog')
    if item.get('hidden') or item.get('restriction'):raise Refused(item.get('restriction') or 'hidden model')
    levels=[x for x in item['efforts'] if x in KNOWN[p]]          # a new word from the provider is not a reason to stop
    if not levels:raise Refused('unknown effort ordering')
    choices=[x for x in SAFE if x in levels and SAFE.index(x)<=SAFE.index(limit)]
    if not choices:raise Refused('no proven effort at or below target')
    return dict(model=model,effort=choices[-1])

def newest(entry,pattern):
    """The highest version of a family that can be used. A blocked one only when there is no other, so that its reason is shown."""
    found=[(not v.get('restriction'),number(k),k) for k,v in entry['models'].items() if pattern.fullmatch(k) and not v.get('hidden')]
    return max(found)[2] if found else None

def family(entry,pattern,alias):
    name=newest(entry,pattern)
    if not name:raise Refused(alias+' unavailable in authenticated picker')
    return name

def codex(entry,tier):
    name=newest(entry,_codex(CODEX[tier]))
    if tier=='complex' and '-' not in CODEX[tier]:
        # A new family: only when Codex itself calls it its most capable one, and it is not older than ours.
        top=[(number(k),k) for k,v in entry['models'].items() if v.get('top') and not v.get('hidden') and not v.get('restriction') and re.fullmatch(r'gpt-\d[\w.-]*',k)]
        if top and (not name or entry['models'][name].get('restriction') or max(top)[0]>number(name) or max(top)[0]==number(name) and not entry['models'][name].get('top')):name=max(top)[1]
    if not name:raise Refused(CODEX[tier]+' absent from authenticated catalog')
    return name

def gemini(entry,limit,tier):
    levels=SAFE[:SAFE.index(safe_level(limit))+1];reason=''
    for name in (GEMINI[tier],GEMINI_ELSE[tier]):
        if not name:continue
        pattern=_gemini(name);found=[]
        for model,v in entry['models'].items():
            m=pattern.fullmatch(model)
            if not m or v.get('hidden'):continue
            if v.get('restriction'):reason=reason or v['restriction'];continue
            if v['efforts']!=[m[2]]:reason=reason or name+' ambiguous or incompatible';continue
            if m[2] in levels:found.append((number(m[1]),levels.index(m[2]),model))
        if found:return max(found)[2]
    raise Refused(reason or GEMINI[tier]+' unavailable within target')

def picks(entry,p):
    """What would be used for hard, everyday and reading work right now."""
    out={}
    for tier in reversed(TIERS):
        try:out[tier]=gemini(entry,'high' if tier=='complex' else 'medium',tier) if p=='antigravity' else codex(entry,tier) if p=='codex' else family(entry,CLAUDE[tier][1],CLAUDE[tier][0])
        except Refused:out[tier]=None
    return out

def choose(p,mode,entry,policy,models,efforts,force_fallback=False,*,task='',phase='independent',disputed=False,math=False,tier=None):
    tier=work(mode,task,tier)
    math=math and tier=='complex' and p=='claude'
    limit=target(mode,task,phase,disputed,policy,tier)
    wanted=efforts.get(p,limit)
    limit=lower(limit,wanted)
    alias,pattern=CLAUDE[tier]
    preferred={'codex':CODEX[tier],'claude':MATH_ALIAS if math else alias,'antigravity':GEMINI[tier]}[p]
    plan=dict(provider=p,preferred_model=preferred,preferred_effort=wanted,target_effort=limit,tier=tier,
              version=entry.get('version'),fallback=None,math_only=math)
    explicit=models.get(p)
    try:
        if entry.get('error'):raise Refused(entry['error'])
        if p=='antigravity':
            if explicit:
                if explicit not in entry['models']:raise Refused('undiscovered model')
                limit=lower(limit,explicit.rsplit('-',1)[-1])
            model=gemini(entry,limit,tier)
        elif p=='codex':model=codex(entry,tier)
        elif math:
            if not difficult(task):raise Refused('isolated difficult math required')
            try:
                name=family(entry,FABLE,MATH_ALIAS)
                plan['preferred_model']=name
                if force_fallback:raise Refused('Fable rejected at runtime')
                candidate=resolve(p,entry,name,limit)
            except Refused as exc:
                model=family(entry,OPUS,CLAUDE['complex'][0])
                plan['fallback']={'from':plan['preferred_model'],'to':model,'reason':str(exc)}
            else:
                if explicit and explicit!=name:raise Refused('Fable required for this proof')
                return plan|candidate
        else:model=family(entry,pattern,alias)
        if explicit and explicit!=model and not (math and FABLE.fullmatch(explicit)):raise Refused('override conflicts with work tier or ceiling')
        if not plan['fallback']:plan['preferred_model']=model
        return plan|resolve(p,entry,model,limit)
    except Refused as exc:return plan|dict(blocked=str(exc))

def plan(mode,catalog,providers,models=None,efforts=None,policy=None,task='',phase='independent',disputed=False,tier=None):
    policy=policy or settings()
    models=overrides(models or {});efforts=overrides(efforts or {})
    check_task(task);check_overrides(models,efforts,task)
    if (models.keys()|efforts.keys())-set(providers):raise Refused('override names an inactive participant')
    return {p:choose(p,mode,catalog[p],policy,models,efforts,task=task,phase=phase,disputed=disputed,
                     math=p=='claude' and difficult(task),tier=tier) for p in providers}

def enforce(p,model,effort,entry,task,limit,policy,tier='complex',fallback=False):
    if lower(effort,limit)!=effort:raise Refused('dispatch exceeds phase ceiling')
    if p=='antigravity':expected=gemini(entry,effort,tier)
    elif p=='claude':
        alias,pattern=CLAUDE[tier]
        if tier=='complex' and difficult(task) and not fallback:alias,pattern=MATH_ALIAS,FABLE
        expected=family(entry,pattern,alias)
    elif p=='codex':expected=codex(entry,tier)
    else:raise Refused('unknown provider')
    if model!=expected:raise Refused('model incompatible with work tier')
    if resolve(p,entry,model,effort)['effort']!=effort:raise Refused('model and effort incompatible')

def usage(calls):
    out={}
    for a in calls:
        p=a['provider']
        row=out.setdefault(p,dict(calls=0,metered_calls=0,reported={},estimated_prompt_tokens=0,seconds=0))
        row['calls']+=1
        if a.get('usage'):
            row['metered_calls']+=1
            row['reported']=dict(Counter(row['reported'])+Counter(a['usage']))
        row['estimated_prompt_tokens']+=a.get('estimated_input',0)
        row['seconds']=round(row['seconds']+a.get('seconds',0),2)
        if a.get('usage'):
            # One comparable view per provider: Claude reports most input in its cache fields.
            from .meter import tokens
            n=tokens(p,a['usage'])
            norm=row.setdefault('normalized',dict(input=0,cache_read=0,output=0))
            for k,src in (('input','input_total'),('cache_read','cache_read'),('output','output')):norm[k]+=n.get(src) or 0
    return out

def compact(evidence,latest,extra,limit=7200):
    """Use local numbered excerpts around cited lines, not whole unchanged files."""
    refs={}
    for reply in latest.values():
        for f in reply['findings'][:4]:
            refs.setdefault(f['path'],set()).add(f['line'])
    snippets=[];seen=set()
    for block in extra+evidence['excerpts']:
        path=block['path'];targets=refs.get(path,set())
        lines=[]
        for line in block.get('lines',[]):
            no=int(line.split(' ',1)[0])
            if (path,no) in seen:continue
            if block not in extra and not any(abs(no-k)<=3 for k in targets):continue
            if len(line.encode())>limit:continue
            seen.add((path,no));lines.append(line);limit-=len(line.encode())
        if lines:snippets.append(dict(path=path,lines=lines))
    return snippets
def dispute(latest,checks=()):
    # Two citations to one reproduced failure (implementation and asserting test) are one issue.
    aliases={(d['test'],d['assertion']):(d['source'],d['line']) for d in checks if isinstance(d,dict) and not d['passed']}
    def positions(r):
        keys={(f['path'],f['line']) for f in r['findings'] if f['severity'] in ('critical','high','medium')}
        return {aliases.get(k,k) for k in keys}
    sets=[positions(v) for v in latest.values()]
    if len(sets)<2:return False
    if any(s!=sets[0] for s in sets[1:]):return True
    return any(x['stance']=='withdraw' for x in latest.values()) and any(sets)

def contrary(latest,p):
    claims=[]
    for author,reply in latest.items():
        if author==p:continue
        for f in reply['findings'][:2]:
            claims.append(dict(claim=f['issue'][:180],location=[f['path'],f['line']],support=f['evidence'][:180],
                               counter=reply['counterexample'][:180],test=f['test'][:130]))
    return claims

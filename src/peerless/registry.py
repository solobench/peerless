"""Account-scoped picker discovery. No review prompts or account payloads on disk."""
import fcntl, json, os, re, select, subprocess as sp, tempfile, time
from pathlib import Path
from . import __version__
from .evidence import STATE, PROVIDERS, Refused, pack
from . import peers

ORDER = ('minimal','low','medium','high','xhigh','max','ultra')
VALID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:+-]{0,99}')
TTL = 21600          # a new model is noticed within six hours, or at once when the program was updated
SOURCES = dict(codex='app-server model/list',claude='Claude Code stream initialize models',
               antigravity='agy models')

def version(p, cwd):
    try:
        r=sp.run([peers.binary(p),'--version'],env=peers.environment(cwd),cwd=cwd,
                 timeout=peers.START,capture_output=True,text=True,check=True)
        return re.search(r'\b\d+\.\d+\.\d+(?:[-.][\w.-]+)?',r.stdout+r.stderr)[0]
    except (OSError,sp.SubprocessError,TypeError):
        return None

def parse(p,rows):
    entries={}
    def add(model,levels,alias='',hidden=False,reason=None):
        if not isinstance(model,str) or not VALID.fullmatch(model):return
        item=entries.setdefault(model,dict(id=model,efforts=[],aliases=[],hidden=bool(hidden)))
        if alias and VALID.fullmatch(alias) and alias not in item['aliases']:item['aliases'].append(alias)
        for level in levels:
            if isinstance(level,str) and VALID.fullmatch(level) and level not in item['efforts']:
                item['efforts'].append(level)
        if reason:item['restriction']=reason
        if hidden:item['restriction']='hidden by provider'
    for row in rows:
        if p=='codex':
            ends=(row.get('upgradeInfo') or {}).get('retirementAt')
            over=type(ends) in (int,float) and ends<=time.time()
            add(row.get('model') or row['id'],[v.get('reasoningEffort') for v in row.get('supportedReasoningEfforts',[])],hidden=row.get('hidden',False),reason='retired by the provider' if over else None)
            if re.search(r'\bmost (?:capable|powerful|intelligent|advanced)\b',str(row.get('description') or ''),re.I) and (row.get('model') or row['id']) in entries:entries[row.get('model') or row['id']]['top']=True
        elif p=='claude':
            key=row.get('value','')
            model=row.get('resolvedModel') or (key if key.startswith('claude-') else None)
            reason='picker marks route unavailable or credit-only' if row.get('disabled') or row.get('requiresUsageCredits') or 'requires usage credits' in str(row.get('description','')).lower() else None
            add(model,row.get('supportedEffortLevels') or [],key,reason=reason)
        else:
            cols=row.split()
            if len(cols)<2 or not cols[0].startswith(('gemini-','claude-','gpt-')):continue
            model=cols[0];suffix=model.rsplit('-',1)[-1]
            reason=None
            if 'orchestrator' in model:reason='multi-model delegation excluded'
            elif not model.startswith('gemini-'):reason='non-Google model excluded for diversity'
            add(model,[suffix] if suffix in ORDER else [],reason=reason)
    for item in entries.values():
        if not item['efforts']:item.setdefault('restriction','no explicit effort advertised')
        if 'persistent' in item['efforts']:item['long_running_modes']=['persistent']
    if not entries:raise Refused('no model capability data')
    return entries

def rpc(p,d):
    prefix,env,work=peers.sandbox(p,d)
    if p=='codex':
        args=['app-server','--listen','stdio://','-c','model_reasoning_effort="medium"']
    else:
        env['CLAUDE_CODE_EFFORT_LEVEL']='xhigh'
        args=['-p','--effort','xhigh','--settings',pack({'maxEffortLevel':'xhigh'}),'--safe-mode','--strict-mcp-config','--tools','','--disable-slash-commands',
              '--permission-mode','dontAsk','--no-session-persistence','--verbose',
              '--input-format','stream-json','--output-format','stream-json']
    child=sp.Popen(prefix+args,cwd=work,env=env,stdin=sp.PIPE,stdout=sp.PIPE,
                   stderr=sp.DEVNULL,start_new_session=True)
    deadline=time.monotonic()+peers.START
    buf=b''
    def send(packet):
        child.stdin.write((pack(packet)+'\n').encode());child.stdin.flush()
    def receive(ident):
        nonlocal buf
        while time.monotonic()<deadline:
            if b'\n' not in buf:
                if not select.select([child.stdout],[],[],.5)[0]:continue
                data=os.read(child.stdout.fileno(),65536)
                if not data or len(buf)>4000000:break
                buf+=data
                continue
            line,buf=buf.split(b'\n',1)
            if not line.strip():continue
            packet=json.loads(line)
            if p=='claude' and packet.get('type')=='control_response' and packet['response'].get('request_id')==ident:
                return packet['response']['response']
            if p=='codex' and packet.get('id')==ident:
                return packet['result']
        raise Refused('model picker did not respond')
    try:
        if p=='claude':
            send(dict(type='control_request',request_id='models',request=dict(subtype='initialize')))
            return receive('models')['models']
        send(dict(id=1,method='initialize',params=dict(clientInfo=dict(name='peerless',title='Peerless',version=__version__))))
        receive(1)
        send(dict(method='initialized',params={}))
        params=dict(limit=200,includeHidden=True);data=[]
        for i in range(2,22):
            send(dict(id=i,method='model/list',params=params))
            page=receive(i);data.extend(page['data'])
            if not page.get('nextCursor'):return data
            params['cursor']=page['nextCursor']
        raise Refused('incomplete model list')
    finally:
        peers.terminate(child)

def fetch(p):
    with tempfile.TemporaryDirectory(dir=STATE,prefix='worker-') as td:
        d=Path(td).resolve();env=peers.environment(d)
        auth=peers.login(p,env,d)
        if auth.startswith('blocked'):raise Refused(auth)
        if p=='antigravity':
            r=sp.run([peers.binary(p),'models'],cwd=d,env=env,timeout=peers.START,capture_output=True,text=True)
            if r.returncode:raise Refused(peers.classify(r.stderr))
            rows=r.stdout.splitlines()
        else:rows=rpc(p,d)
        return parse(p,rows)

def simulated():
    """Model names for the offline example. No provider program is asked."""
    from . import routing
    out={p:dict(version='simulated',models={}) for p in PROVIDERS}
    for name,version in zip(routing.CODEX.values(),('6','6.2','6.3')):m=name if '-' in name else f'gpt-{version}-{name}';out['codex']['models'][m]=dict(id=m,efforts=list(routing.SAFE))
    for alias,version in (('opus','5-6'),('sonnet','5-6'),('haiku','5-5')):
        m=f'claude-{alias}-{version}';out['claude']['models'][m]=dict(id=m,efforts=list(routing.SAFE),aliases=[alias])
    for family in routing.GEMINI_NAMES:
        for level in routing.SAFE:m=f'{routing.GEMINI_PREFIX}-4-{family}-{level}';out['antigravity']['models'][m]=dict(id=m,efforts=[level])
    return out
def read(state=STATE,refresh=False,providers=PROVIDERS,rejected=None):
    if (state/'SIMULATION').is_file():return {p:v for p,v in simulated().items() if p in providers}
    state.mkdir(parents=True,mode=0o700,exist_ok=True)
    if state.is_symlink() or state.stat().st_mode & 0o077:raise Refused('unsafe registry directory')
    file=state/'models.json'
    with (state/'models.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:cache=json.loads(file.read_text())
        except (FileNotFoundError,ValueError):cache={}
        dirty=False
        for p in providers:
            if p not in PROVIDERS:raise Refused('unknown provider')
            old=cache.get(p,{});v=version(p,state)
            if not refresh and not rejected and v and old.get('version')==v and time.time()-old.get('checked',0)<(0 if 'sign-in' in old.get('error','') else 60 if old.get('error') else TTL):
                continue
            entry=dict(version=v,source=SOURCES[p],checked=time.time(),models={})
            try:
                if not v:raise Refused('blocked: the program did not answer in time, the computer may be busy. Try again' if peers.runnable(Path(peers.binary(p))) else 'blocked: CLI absent or version unknown')
                entry['models']=fetch(p)
                if rejected and rejected[0]==p=='antigravity':
                    from .evidence import model_table
                    names=sorted({v for k,v in model_table()['antigravity'].items() if k!='prefix'},key=len,reverse=True)
                    family=next((n for n in names if '-'+n+'-' in rejected[1]),rejected[1])
                    for k,v in entry['models'].items():
                        if '-'+family+'-' in k:v['restriction']=family+' rejected, no substitution'
                if rejected and rejected[0]==p and rejected[1] in entry['models']:
                    entry['models'][rejected[1]]['restriction']='model rejected at runtime, refresh to recheck'
            except Refused as e:entry['error']=str(e)
            except Exception as e:entry['error']='catalog unavailable ('+type(e).__name__+')'
            cache[p]=entry;dirty=True
        if dirty:
            fd,path=tempfile.mkstemp(dir=state,prefix='model-registry-')
            try:
                with os.fdopen(fd,'w') as f:
                    json.dump(cache,f,indent=2);f.flush();os.fsync(f.fileno())
                os.replace(path,file)
            finally:Path(path).unlink(missing_ok=True)
    return cache

def authorization(p):
    """Only bind account-level reader caches where the native CLI exposes a stable account identity."""
    if p!='claude':return None
    from .evidence import digest
    try:
        with tempfile.TemporaryDirectory(dir=STATE) as name:
            result=sp.run([peers.binary(p),'auth','status','--json'],cwd=name,env=peers.environment(Path(name)),capture_output=True,timeout=peers.START,check=True)
            record=json.loads(result.stdout)
            if record.get('authMethod')=='claude.ai' and record.get('email'):
                return digest(pack([record['email'],record.get('orgId'),record.get('subscriptionType')]))
    except (OSError,sp.SubprocessError,ValueError):pass
    return None

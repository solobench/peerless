"""Job store and review engine: queueing, rounds, stopping rules, budgets and results."""
import contextlib, concurrent.futures,fcntl,json,os,re,sqlite3,sys,subprocess as sp,threading,time,uuid,shutil
from pathlib import Path as P
from .evidence import self_command, location_env, auto_scope
from .evidence import (SHORTENED, BASE, STATE, HOME, PROVIDERS, config, pack, digest, root_of, identity, clean, scrub,
                      snapshot,verify,constants_checks,Refused,eligible)
from . import lifecycle, sessions, live_evidence as live
from . import savings, peers, registry, routing, meter, planner, memory, brief, optimization, staged, track, journal, demo
APP=P(__file__).resolve().parent
ACTIVE=('planning','reading','queued','collecting','independent','challenge','resolution','solution_check','checking')
FINAL=('complete','partial','blocked','cancelled','stale','failed','interrupted')
def compact_status(summary):
    # The fixed route, full setup and selection are available at start and in the final receipt.
    return {k:v for k,v in summary.items() if k not in ('routing','coordinator','seats')}
def agreed(j,version,root):
    """Between a preview and the first call the files may have changed. Then nothing is sent. `expect` is what the preview showed."""
    from . import staged
    want=j.get('expect') or {}
    if version and want.get('identity') and want['identity']!=version:raise Refused('the files changed between the preview and the start. Nothing was sent')
    for path,was in (want.get('files') or {}).items():
        try:now=digest(staged.plain(root,path))
        except (OSError,Refused):now=None
        if now!=was:raise Refused(f'{path} changed between the preview and the start. Nothing was sent')


STARTING, RUNNING, BEAT = 180, 120, 8          # seconds a review may stay silent before it counts as stopped. A very busy computer needs minutes, not seconds


class Store:
    def __init__(self,state=STATE):
        self.state=state;self.patience=12          # seconds to wait for a busy records file
        self.connection="";self.person=False;self.seats=set()          # person: a plain terminal, not a shell an assistant opened
        state.mkdir(parents=True,exist_ok=True,mode=0o700)
        if state.is_symlink() or state.stat().st_mode&0o077:raise Refused('state permissions')
        self.file=state/'reviews.sqlite3'
        with self.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, project TEXT, caller TEXT, dedup TEXT, phase TEXT, updated REAL, owner TEXT, lease REAL, cancel INT, data TEXT)')
            lifecycle.init(db);meter.init(db);memory.init(db,config()['retention_days']);journal.init(db)
            db.execute('CREATE INDEX IF NOT EXISTS project_jobs ON jobs(project,updated)')
            db.execute('DELETE FROM jobs WHERE updated<? AND lease<?',(time.time()-86400*config()['retention_days'],time.time()))
            db.execute("UPDATE jobs SET phase='interrupted',lease=0 WHERE lease>0 AND lease<?",(time.time(),))
        lifecycle.cleanup(self)
        from . import builds,talk
        for kept in (builds,talk):kept.purge(self,before=time.time()-86400*config()['retention_days'])
        for d in state.glob('worker-*'):
            if d.is_dir() and not d.is_symlink() and time.time()-d.stat().st_mtime>1800:shutil.rmtree(d,ignore_errors=True)
    def rest(self):
        """A person holds a task only while their command runs. Afterwards any assistant may continue at once."""
        if self.seats:
            with self.db() as db:
                for run,who in self.seats:db.execute('UPDATE runs SET lease=0 WHERE id=? AND owner=?',(run,who))
            self.seats.clear()
    @contextlib.contextmanager
    def db(self,wait=0):
        with contextlib.closing(sqlite3.connect(self.file,timeout=wait or self.patience)) as db:
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA secure_delete=ON')
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db
    def bind(self,db,root,caller,request=''):
        _,b=lifecycle.open_project(db,root,caller,self.connection,request=request)
        return b
    def settings(self,root):
        root=P(root)
        with self.db() as db:
            return config()|dict(boundaries=lifecycle.exclusions(db,root),registered={r[1] for r in lifecycle.independent(db)},allow=journal.allowed(db,root))
    def lookup(self,db,root,caller,jid,worker=False):
        if worker:
            saved=db.execute('SELECT data FROM jobs WHERE id=? AND caller=?',(jid,caller)).fetchone()
            if not saved:raise Refused('unavailable review')
            b=json.loads(saved[0])['binding']
            lifecycle.validate(db,lifecycle.resolve_project(db,root)[0],b)
        else:b=self.bind(db,root,caller)
        r=db.execute('SELECT * FROM jobs WHERE id=? AND project=? AND caller=?',(jid,b['project'],caller)).fetchone()
        if not r:raise Refused('no matching project, caller and job')
        data=json.loads(r['data'])
        if data['binding']['stream']!=b['stream']:raise Refused('select the matching workstream')
        return r,data
    def abandon(self,jid,owner):
        """Starting was broken off. Not picked up yet: it never runs. Already picked up: it is asked to stop. Either way the project is free again."""
        with self.db() as db:
            if not db.execute("UPDATE jobs SET phase='cancelled',lease=0 WHERE id=? AND owner=? AND phase='queued'",(jid,owner)).rowcount:db.execute('UPDATE jobs SET cancel=1 WHERE id=? AND owner=?',(jid,owner))
    def watch(self,sub,jid,owner):
        """A worker that ended without a result is noticed at once, not when its time runs out."""
        sub.wait()
        with contextlib.suppress(sqlite3.Error),self.db(60) as db:db.execute("UPDATE jobs SET phase='interrupted',lease=0 WHERE id=? AND owner=? AND lease>0",(jid,owner))
    def spawn(self,root,caller,jid,owner):
        """The second half of start(launch=False): nothing can be sent before this."""
        try:
            sub=sp.Popen(self_command('worker',caller,jid),cwd=BASE,
                stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=sp.DEVNULL,start_new_session=True,
                env={'HOME':str(HOME),'PATH':'/usr/bin:/bin','LANG':'en_US.UTF-8',**location_env()})
            sub.stdin.write(pack([str(root),owner]).encode());sub.stdin.close()
            threading.Thread(target=self.watch,args=(sub,jid,owner),daemon=True).start()
        except Exception:
            with self.db() as db:db.execute("UPDATE jobs SET phase='failed',lease=0 WHERE id=?",(jid,))
            raise Refused('background launch failed')
    def start(self,root,caller,task,assessment='',scope='auto',peer='',request_id='',debate=False,budget=10,
              parent='',fix=False,recheck=False,batch=0,launch=True,mode="auto",models=None,efforts=None,participation="auto",paths=None,memory='auto',
              focus=(),blind=False,label='',authors=(),subject=None,expect=None):
        if os.getenv('PEERLESS_CHILD'):raise Refused('child cannot schedule')
        root=root_of(root)
        if scope=='auto':scope=auto_scope(root,task)
        if caller not in PROVIDERS or scope not in ('changes','project','staged')+(('candidate','build','talk') if subject else ()) or peer==caller or (peer and peer not in PROVIDERS):raise Refused('invalid route or scope')
        if len(task)>1600 or len(assessment)>1200 or not task.strip() or scrub(task)[1] or scrub(assessment)[1]:raise Refused('short sanitized task and assessment required')
        if not isinstance(budget,int) or not 1<=budget<=10 or not 0<=batch<=999:raise Refused('invalid limits')
        if recheck and not parent:raise Refused('a fix review parent is required')
        with self.db() as db:
            binding=self.bind(db,root,caller,request_id and digest(request_id))
        c=self.settings(root);project=binding['project'];now=time.time()
        with self.db() as db:
            if lifecycle.resolve_project(db,root)[0]!=root:
                raise Refused('use the canonical workspace root for reviews, or explicitly register an independent nested workspace')
        routing.check_task(task)
        policy=routing.settings()
        table=meter.settings()
        quant=str(root) in c['quant_roots']
        if recheck or fix:peer=''
        route=planner.classify(task,caller,mode,peer,debate,fix or recheck,quant,scope,participation)
        if scope=='talk':route['tier']='complex' if subject.get('hard') else 'bounded'          # the task is only a label here, the question decides
        mode,why=route['mode'],route['mode_reason']
        debate=route['debate']
        wanted=route['peers']
        models=routing.overrides(models or {});efforts=routing.overrides(efforts or {})
        routing.check_overrides(models,efforts,task)
        if route['choose_one'] and not parent:
            here=peers.available(c,exclude=(caller,));eligible_peers=[p for p,why in here.items() if why is None] or [p for p in here if p not in c['disabled']]
            if models or efforts:eligible_peers=[p for p in eligible_peers if p in set(models)|set(efforts)]
            if eligible_peers:
                choices=routing.plan(mode,registry.read(providers=eligible_peers),eligible_peers,models,efforts,policy,task=task,tier=route['tier'])
                picked,why_pick=meter.choose_single(self,eligible_peers,route['domain'],choices,table,project)
                wanted=[picked];route.update(peers=wanted,basis=why_pick)
        selectors=[] if scope in ('candidate','build','talk') else live.needs(task,paths)
        for spec in selectors:
            if scrub(spec)[1]:raise Refused('sensitive evidence selector')
        if parent and not selectors:
            with self.db() as db:
                _,prior=self.lookup(db,root,caller,parent)
                selectors=prior.get('selectors',[])
        if scope!='talk' and (scope!='project' or subject):track.seat(self,root,caller,project,label)
        blind=blind or lifecycle.asks_blind(task)
        issues=[] if blind or parent or scope in ('build','talk') else track.open_issues(self,root,caller,project,scope,only=focus,run=label,subject=subject)
        if focus and len(issues)<len(set(focus)):raise Refused('unknown issue, see peerless status for the open ones')
        key=digest(pack([selectors,project,binding["stream"],caller,task,scope,peer,parent,recheck,batch,request_id,fix,debate,mode,models,efforts,participation,policy]+([issues,label] if issues or label else [])+(['blind'] if blind else [])+([subject] if subject else [])))
        jid=uuid.uuid4().hex;owner=uuid.uuid4().hex
        size=savings.whole(root,c,scope) if scope in ('staged','changes') and not subject else None          # reads Git, so not while the records are locked for every project
        with self.db() as db:
            active=db.execute('SELECT * FROM jobs WHERE project=? AND lease>?',(project,now)).fetchone()
            if active:
                if active['dedup']==key:return dict(job=active['id'],state=active['phase'],reused=True)
                raise Refused('an active review already holds this project lease')
            if request_id:
                prev=db.execute('SELECT id,phase,data FROM jobs WHERE dedup=? ORDER BY updated DESC LIMIT 1',(key,)).fetchone()
                if prev:
                    past=json.loads(prev['data']).get('manifest',{})
                    if past and prev['phase']=='complete' and not self.changes(root,past,c,task,scope):
                        return dict(job=prev['id'],state=prev['phase'],reused=True)
            envelope=table['envelopes'][route['route']]
            initial=min(c['calls'],budget,envelope[2]);lineage=jid;prev_digest=None;count=0;prior=None
            if parent:
                prev,prior=self.lookup(db,root,caller,parent)
                if why=='ordinary development' or recheck:
                    mode,why=prior.get('mode','standard'),'inherited review'
                if not peer and participation=='auto' and not recheck and wanted and not route['debate'] and route['choose_one'] and prior['peers']:wanted=prior['peers']
                if recheck:wanted=[p for p in PROVIDERS if p!=caller]
                if recheck or route['intent']=='review' and prior.get('routing',{}).get('tier')=='complex':
                    route['tier']='complex'
                route.update(peers=wanted,mode=mode)
                models=models or prior.get('model_overrides',{})
                efforts=efforts or prior.get('effort_overrides',{})
                if prev['phase'] not in ('complete','partial'):raise Refused('parent review unavailable')
                if recheck and (not prior['fix'] or prior['recheck']):raise Refused('no reserved re-review')
                if not recheck and prior['recheck']:raise Refused('corrective pass complete')
                prev_digest=prior['manifest']['snapshot'];lineage=prior['lineage']
                existing=[json.loads(x[0]) for x in db.execute('SELECT data FROM jobs WHERE project=?',(project,))]
                family=[j for j in existing if j['lineage']==lineage]
                if any(j['recheck'] for j in family):raise Refused('re-review already used')
                count=sum(len(j['calls']) for j in family)
                initial=min(initial,prior['ceiling']-count)
                if any(a.get('identity_conflict') for row in family for a in row['calls'] if a['provider'] in wanted):raise Refused('provider mismatch in lineage, no further calls')
                fix=prior['fix']
            allowance=min(initial,2) if recheck else initial-(2 if fix else 0)
            # Two-assistant setups: plan only reviewers that exist here, and say which were skipped.
            status=peers.available(c,exclude=(caller,))
            skipped={p:status[p] for p in wanted if status.get(p)}
            named=peer or route.get('peer')         # also a reviewer named in the task text: never substitute one
            if named in skipped:raise Refused(f'{named} is not available here: {skipped[named]}')
            wanted=[p for p in wanted if p not in skipped]
            if skipped and not wanted:wanted=[p for p,why in status.items() if why is None][:1]
            solo=False
            if skipped and not wanted:
                # Only one assistant on this machine: a fresh, blind session of the same assistant reviews.
                # It gets no chat, only the focused packet, and runs without Peerless tools (no recursion).
                if peers.available(c).get(caller) is None:
                    wanted=[caller];solo=True
                else:raise Refused('no other assistant is available: '+'; '.join(f'{p} {why}' for p,why in status.items() if why))
            route.update(peers=wanted)
            seats=list(wanted)
            if mode=='council' and not recheck and not route['peer'] and route['intent']=='review' and not parent:
                if len(wanted)!=2 and not (len(wanted)==1 and skipped):raise Refused('council needs both peers')
                # The initiating host is the third participant. No recursive same-provider generation.
            if (models.keys()|efforts.keys())-set([caller] if route['tier']=='reading' else seats):
                if not recheck:raise Refused('override names an inactive reviewer')
                models={p:v for p,v in models.items() if p in seats}
                efforts={p:v for p,v in efforts.items() if p in seats}
            if allowance<len(seats):raise Refused('insufficient family budget')
            if debate and allowance<2*len(seats) and not parent:raise Refused('not enough calls for independent and challenge rounds')
            lifecycle.event(db,binding,'TASK_STARTED')
            data=dict(selectors=selectors,solo=solo,binding=binding,job=jid,lineage=lineage,parent=parent,prior_snapshot=prev_digest,scope=scope,task=task,caller=caller,peers=wanted,
                mode=mode,mode_reason=why,seats=seats,model_overrides=models,effort_overrides=efforts,selection={},notices=[f'{p} skipped: {why}' for p,why in skipped.items()]+([f'solo review: no other assistant here, so a fresh {caller} session reviews blind'] if solo else []),routing=route,envelope=envelope,policy=policy,budget_id=digest(pack(table)),
                coordinator=dict(provider=caller,actual_model='unverified',effective_effort='unverified',
                             control='external session, cannot enforce model or effort retroactively',setup=brief.setup(caller,route['tier'],mode,task)),
                assessment=assessment or 'two reviewers plus coordinator (no initial assessment)',fix=fix,recheck=recheck,batch=batch,
                created=now,deadline=now+c['job_seconds'],budget=allowance,ceiling=prior['ceiling'] if prior else initial,debate=debate,
                calls=[],events=[['queued',now]],rounds=[],checks=[],missing=[],decisions=[],dismissed=[],unresolved=[],
                skipped=skipped)
            # Project-folder memory for reviewers: only when it was asked for. Nothing beyond the preview goes out by itself.
            level='none' if blind else lifecycle.memory_level(task,memory)
            if parent and prior.get('memory')=='none':level='none'         # a follow-up never shares more than its review did
            data.update(blind=blind,open_issues=issues,focus=list(focus),authors=list(authors),subject=subject,expect=expect)
            data['whole_tokens']=size
            data['memory']=level;data['project_facts']=lifecycle.review_facts(db,project,root,level)
            db.execute('INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?)',(jid,project,caller,key,'queued',now,owner,time.time()+STARTING,0,pack(data)))
        try:
            data['run']=track.opened(self,root,caller,data,label)
            if data['run']:
                with self.db() as db:db.execute("UPDATE jobs SET data=? WHERE id=? AND phase='queued'",(pack(data),jid))
            if launch:self.spawn(root,caller,jid,owner)
        except BaseException:          # Ctrl+C included: nobody may wait for a review that will never run, and none may run unseen
            self.abandon(jid,owner);raise
        return dict(job=jid,state='queued',routing=route,coordinator=data['coordinator'],caller=caller,peers=wanted,mode=mode,seats=seats,**({} if launch else dict(owner=owner)))
    def supplement_changes(self,root,m,c):
        if not m.get('supplement'):return []
        with live.Resolver(root,c) as reader:return reader.check(m['supplement'],True)
    def changes(self,root,m,c,task,scope):
        if scope in ('build','talk'):return []
        if scope in ('staged','candidate'):return staged.difference(root,c,m,scope,(m or {}).get('subject'))
        if m.get('live'):
            with live.Resolver(root,c,task) as r:return r.check(m,True)
        if not m:return ['no evidence']
        return delta(m,snapshot(root,task,scope,c,refresh=m)[0])+self.supplement_changes(root,m,c)
    def view(self,root,caller,jid,mode='status',wait=0):
        root=root_of(root);until=time.time()+max(0,min(20,wait))
        while True:
            with self.db() as db:
                r,d=self.lookup(db,root,caller,jid)
                if mode=='cancel' and r['phase'] in ACTIVE:
                    db.execute('UPDATE jobs SET cancel=1 WHERE id=?',(jid,))
                    return dict(job=jid,state='cancellation requested')
                state=r['phase']
                if state in ACTIVE and r['lease']<time.time():state='interrupted'
            if state in FINAL or time.time()>=until:break
            time.sleep(.5)
        m=d.get('manifest',{})
        summary=dict(routing=d.get('routing'),state=state,job=jid,caller=caller,peers=d['peers'],snapshot=m.get('snapshot'),remaining=d['budget']-len(d['calls']),
            health={p:next((x['status'] for x in reversed(d['calls']) if x['provider']==p),'not called') for p in d.get('seats',d['peers'])},
            notices=d.get('notices',[]),coordinator=d.get('coordinator',{}),mode=d.get('mode','legacy'),seats=d.get('seats',d['peers']),round_count=len(d['rounds']),
            missing=d['missing'],next='review_status with wait=15' if state in ACTIVE else 'review_result')
        if mode=='status' and state in ('complete','partial') and m:
            if self.changes(root,m,self.settings(root),d['task'],d['scope']):summary['state']='stale'
        if mode=='status' or state in ACTIVE:return compact_status(summary)
        if m.get('live'):
            changed=self.changes(root,m,self.settings(root),d['task'],d['scope'])
            if changed:summary.update(state='stale',changed=changed[:40])
            summary.update(coverage={k:m[k] for k in ('inventory','ranges','redactions','required')},
                           preflight=d.get('preflight'),delivery=d.get('delivery'),recovery=d.get('recovery'))
            if not changed:
                with staged.source(root,self.settings(root),d['scope'],d.get('subject')) as (src,sc),live.Resolver(src,sc,d['task']) as reader:
                    for row in (d.get('local') or {}).get('evidence',[])+d.get('extraction',[]):
                        k=row['path']
                        data,_=reader.read(k)
                        if digest(data)==m['files'][k]['sha256']:row['excerpt']=clean(scrub(data.decode())[0].splitlines()[row['line']-1],380)
            m={}
        if m:
            with staged.source(root,self.settings(root),d['scope'],d.get('subject')) as (src,sc):
                current,live_evidence,live_text=snapshot(src,d['task'],'changes' if d['scope'] in ('staged','candidate') else d['scope'],sc,d['batch'],
                    refresh=None if d.get('local') or d.get('retrieved') or d.get('extraction') else m)
            changes=self.changes(root,m,self.settings(root),d['task'],d['scope']) if d['scope'] in ('staged','candidate') else delta(m,current)+self.supplement_changes(root,m,self.settings(root))
            if changes:summary.update(state='stale',changed=changes[:40],action='refresh affected evidence before any fix')
            if not changes:
                for q in d.get('retrieved',[]):
                    if q['available']:q['excerpt']=clean(live_text[q['path']][q['line']-1],350)
                # Rehydrate only at the trusted request boundary. Never put original excerpts into SQLite.
                for rows in [(d.get('local') or {}).get('evidence',[]),d.get('extraction',[])]:
                    for item in rows:
                        k,no=item['path'],item['line']
                        if k in live_text and 1<=no<=len(live_text[k]):item['excerpt']=clean(live_text[k][no-1],350)
                if 'changed' in (d.get('local') or {}):
                    d['local']['diff']=[dict(path=b['path'],excerpt=clean(b['changes'],1700)) for b in live_evidence['excerpts'] if b.get('changes')][:6]
            summary.update(coverage={k:m[k] for k in ('inventory','batch','batches','ranges','omissions','redactions','head')})
        summary.update(coverage_table=d.get('coverage_table'),memory=m.get('memory'),local=d.get('local'),extraction=d.get('extraction'),reused=d.get('reused'),
                       counterfactuals=d.get('counterfactuals'),forecast=d.get('forecast'),mode_reason=d.get('mode_reason'),selection=d.get('selection',{}),usage=routing.usage(d['calls']),
                       duration_seconds=round(r['updated']-d['created'],2),stop_reason=d.get('stop_reason',state))
        if d.get('coordinator') and mode!='detail':summary['coordinator']={k:v for k,v in d['coordinator'].items() if k!='brief'}
        if summary['state']=='stale':
            return {k:v for k,v in summary.items() if k not in ('local','coordinator','memory','extraction')}|dict(
                action='Review current evidence before using any conclusion',local=None,extraction=[],calls=d.get('calls',[]),findings=[],decisions=[],rounds=[])
        if mode=='detail':return d|summary
        # The normal result carries compact receipts. Process proof and forecasts remain available in detail.
        for k in ('selection','forecast','seats'):summary.pop(k,None)
        d['calls']=[{k:v for k,v in a.items() if k in ('provider','role','round','phase','status','requested_model','requested_effort','dispatched_model','dispatched_effort','actual_model','effective_effort','session_model','session_effort','response_seconds','seconds','usage','fallback','identity_conflict','constraint','diagnostic','validation','images','batch','estimated_input')}|dict(estimated_credits=a.get('accounting',{}).get('estimated_credits')) for a in d['calls']]
        return summary|{k:d.get(k) for k in ['assessment','recommendation','findings','unresolved','retrieved','checks','calls','peer_positions','math_review','reconsider','dismissed','decisions','events','reason']}
    def usage(self,root,caller='codex'):
        with self.db() as db:project=self.bind(db,root_of(root),caller)["project"]
        with self.db() as db:
            data=[json.loads(r[0]) for r in db.execute('SELECT data FROM jobs WHERE project=?',(project,))]
            turns=[json.loads(r[0]) for r in db.execute('SELECT receipt FROM usage_events WHERE project=?',(project,))]
            turns=[v for v in turns if 'plan' in v]
        return dict(project=project,working=routing.usage(turns),ledger=meter.totals(self,project),reviews=len(data),providers=routing.usage([a for j in data for a in j['calls']]),
                    scope='local review and working turns, excludes external host chats')
    def history(self,root,caller,mode='history'):
        root=root_of(root)
        with self.db() as db:
            b=self.bind(db,root,caller)
            if lifecycle.resolve_project(db,root)[0]!=root:raise Refused('use workspace root for history')
            project=b['project']
        with self.db() as db:
            if mode=='forget':
                if db.execute('SELECT 1 FROM jobs WHERE project=? AND lease>?',(project,time.time())).fetchone():raise Refused('cancel active work first')
                from . import talk
                talk.purge(self,project)
                for table in ['symbols','facts','learning','events','runs']:db.execute('DELETE FROM '+table+' WHERE project=?',(project,))
                db.execute('DELETE FROM knowledge WHERE id IN (SELECT id FROM memory_records WHERE provenance IN (SELECT id FROM jobs WHERE project=?))',(project,))
                db.execute('DELETE FROM memory_records WHERE provenance IN (SELECT id FROM jobs WHERE project=?)',(project,))
                for table in ['usage_events','review_results']:
                    field='request' if table=='usage_events' else 'id'
                    db.execute('DELETE FROM '+table+' WHERE '+field+' IN (SELECT id FROM jobs WHERE project=?)',(project,))
                db.execute("UPDATE allowance SET project='',family='' WHERE project=? AND family IN (SELECT id FROM jobs WHERE project=?)",(project,project))
                return {'deleted':db.execute('DELETE FROM jobs WHERE project=?',(project,)).rowcount}
            rows=db.execute('SELECT * FROM jobs WHERE project=? ORDER BY updated DESC',(project,)).fetchall()
            if mode!='export':rows=[r for r in rows if json.loads(r['data'])['binding']['stream']==b['stream']]
        if not rows:return []
        if mode=='export':return [dict(json.loads(r['data']),state=r['phase']) for r in rows]
        now=None;c=self.settings(root)
        out=[]
        for r in rows[:12]:
            j=json.loads(r['data']);m=j.get('manifest')
            if m and not m.get('live') and now is None:now=snapshot(root,'','project',c)[0]
            outdated=bool(m and (self.changes(root,m,c,j['task'],j['scope']) if m.get('live') or j['scope'] in ('staged','candidate','build','talk') else delta(m,now)+self.supplement_changes(root,m,c)))
            out.append(dict(handoff=j.get('handoff') if m and not outdated else None,job=r['id'],caller=r['caller'],mode=j.get('mode','legacy'),updated=r['updated'],state=r['phase'],task=j['task'],stale=r['phase']=='stale' or outdated,
                            decisions=[] if outdated else j['decisions'],unresolved=[] if outdated else j['unresolved'][:4],dismissed=[] if outdated else j['dismissed'][:4],checks=[] if outdated else j['checks'][:4]))
        return out
def delta(a,b):
    changes=[k for k in a['files'].keys()|b['files'].keys() if a['files'].get(k)!=b['files'].get(k)]
    if not changes and a['snapshot']!=b['snapshot']:changes=['HEAD or branch']
    return sorted(changes)

def group(replies,manifest,texts):
    groups={}
    for p,rep in replies.items():
        for f in rep['findings']:
            path=f['path'];line=f['line']
            if path not in manifest['files']:
                continue
            supported=any(a<=line<=b for a,b in manifest['ranges'].get(path,[])) and 1<=line<=len(texts[path]) and '[redacted]' not in texts[path][line-1]
            key=(path,line)
            words=set(re.findall(r'\w{4,}',(f['issue']+' '+f['impact']).lower()))
            bucket=groups.setdefault(key,[])
            found=next((g for g in bucket if words&g['_words'] or g['issue'].casefold()==f['issue'].casefold()),None)
            if found:
                found['authors'].append(p);found['_words']|=words
                found['alternatives'].append(dict(author=p,issue=f['issue'],evidence=f['evidence']))
            else:
                bucket.append(dict(f,authors=[p],alternatives=[],_words=words,verification='location present, verify claim' if supported else 'unverified location'))
    findings=[g for v in groups.values() for g in v]
    for item in findings:item.pop('_words')
    return sorted(findings,key=lambda f:['critical','high','medium','low'].index(f['severity']))
def synopsis(reply):
    return dict(verdict=reply['verdict'][:230],stance=reply['stance'],counter=reply['counterexample'][:200],
                claims=[{k:str(f[k])[:200] for k in ('issue','path','line','evidence','severity','fix','test')} for f in reply['findings'][:3]])

def run(store,root,caller,jid,owner,adapter=peers.invoke,planner=None):
    if adapter is peers.invoke and demo.active(store.state):adapter=demo.adapter      # only inside a folder made by `peerless demo`
    store.patience=60          # nobody presses Ctrl+C here, so a busy records file may take its time
    from . import talk
    root=root_of(root);c=store.settings(root);lock=threading.RLock();stop_event=threading.Event()
    with store.db() as db:
        row,j=store.lookup(db,root,caller,jid,worker=True)
        if row['owner']!=owner or row['phase']!='queued' or row['lease']<time.time():return
        if not db.execute("UPDATE jobs SET phase='collecting',lease=? WHERE id=? AND owner=? AND phase='queued'",(time.time()+RUNNING,jid,owner)).rowcount:return
        parent=store.lookup(db,root,caller,j['parent'],worker=True)[1] if j['parent'] else None
    def save(phase=None):
        if phase in ('complete','partial') and j['scope'] in ('staged','candidate') and store.changes(root,j.get('manifest'),store.settings(root),j['task'],j['scope']):phase='stale'
        with lock,store.db() as db:
            if phase:j['events'].append([phase,time.time()])
            n=db.execute('UPDATE jobs SET phase=COALESCE(?,phase),updated=?,lease=?,data=? WHERE id=? AND owner=? AND lease>0',
                 (phase,time.time(),0 if phase in FINAL else time.time()+RUNNING,pack(j),jid,owner)).rowcount
            if not n:stop_event.set()
            elif phase in FINAL:lifecycle.finish_review(db,j,phase)
    def stop():
        if stop_event.is_set() or time.time()>=j['deadline']:return True
        try:
            with store.db() as db:r=db.execute('SELECT cancel,owner,lease FROM jobs WHERE id=?',(jid,)).fetchone()
        except sqlite3.OperationalError:return False          # the records are busy: a call that is already paid for is not thrown away for that. Asked again in a moment
        # 2 means: let running calls finish, start no new one.
        waiting=r and r['cancel']==2 and not any(a['status']=='started' for a in j['calls'])
        return not r or r['cancel']==1 or waiting or r['owner']!=owner or r['lease']<time.time()
    def heartbeat():
        while not stop_event.wait(BEAT):
            try:
                with store.db(10) as db:
                    if not db.execute('UPDATE jobs SET lease=? WHERE id=? AND owner=? AND lease>?',(time.time()+RUNNING,jid,owner,time.time())).rowcount:return
            except sqlite3.OperationalError:continue          # the records are busy: try again at the next beat, never stop checking in
    threading.Thread(target=heartbeat,daemon=True).start()
    disabled_routes=set()
    def ask(p,payload,n,phase,material=False,math_task=None,reserve=0,images=(),batch=0):
        if view and staged.unseen(view.scope) and (payload.get('evidence') or {}).get('excerpts'):payload=payload|dict(evidence=payload['evidence']|dict(also_changed=staged.unseen(view.scope)))          # numbered lines do not show these
        # The only generation dispatcher. Inputs come from the immutable job, never from a file or peer.
        question=math_task or j['task']
        tier='reading' if phase in ('reading','planning') else 'complex' if math_task else j['routing']['tier']
        math=tier=='complex' and p=='claude' and routing.difficult(question)
        role='planner' if phase=='planning' else 'math subproblem' if math_task else 'reader' if tier=='reading' else 'peer'
        rejected=False
        for attempt in range(2):
            if stop() or p in disabled_routes:return
            with store.db() as db:
                lifecycle.validate(db,lifecycle.resolve_project(db,root)[0],j['binding'])
                if lifecycle.exclusions(db,root)!=c['boundaries']:raise Refused('workspace boundaries changed')
            current_policy=routing.settings()
            if current_policy!=policy:raise Refused('routing changed during review')
            if p in config()['disabled']:return
            entry=registry.read(providers=[p])[p]
            choice=routing.choose(p,j['mode'],entry,current_policy,j['model_overrides'],j['effort_overrides'],
                                  rejected,task=question,phase=phase,disputed=material,math=math,tier=tier)
            if 'blocked' in choice:
                with lock:
                    j['missing'].append(p+' '+choice['blocked']);save()
                return
            routing.enforce(p,choice['model'],choice['effort'],entry,question,choice['target_effort'],policy,tier,bool(choice['fallback']))
            inp,out,_=j['envelope']
            if phase=='reading':inp,out=8000,500
            if phase=='planning':inp,out=1500,350
            if phase=='building':inp,out=12000,9000
            if phase=='talking':inp,out=12000,900
            if phase!='talking' and (n>1 or j['parent'] and phase!='reading'):
                inp=min(2000,inp)
                # A scoped recovery can contain several requested sources or images.
                # Keep it within the original configured reply ceiling.
                if not (phase=='resolution' and (m.get('live') or m.get('supplement'))):out=min(500,out)
            invocation=c|dict(models={p:choice['model']},efforts={p:choice['effort']},mode=j['mode'],phase=phase,
                    policy_task=question,math_only=math,disputed=material,policy=policy,limit=choice['target_effort'],
                    tier=tier,fallback=bool(choice['fallback']),domain=j['routing']['domain'],reply_tokens=out if phase=='building' else min(out,c['reply_tokens']),
                    lean_framing=optimization.settings()['lean_framing'])
            if images:invocation['images']=images
            if phase=='talking':invocation['context_tokens']=talk.CONTEXT          # long files are what it is for, and the size was checked before
            payload['nonce']=uuid.uuid4().hex[:16]
            if n==1 and role=='peer' and j.get('open_issues'):payload['open_issues']=j['open_issues']
            if n==1 and role=='peer' and (j.get('subject') or {}).get('kind')=='challenge':payload['challenge']=j['subject']['challenge']
            estimate=(len(peers.prompt(payload,n,invocation).encode())+2)//3+sum(v['estimate'] for v in images)
            if phase=='planning' and estimate>1500:return
            if estimate>invocation['context_tokens']:
                with lock:
                    j['missing'].append(p+' essential evidence exceeds context, narrow the selected component');save()
                return
            peer_binding=None
            if adapter is peers.invoke:
                from . import native
                try:principal=native.principal(p,store.state)
                except (Refused,sp.SubprocessError,OSError,ValueError):
                    # No evidence dispatched. One unavailable login must not erase other valid replies.
                    with lock:
                        disabled_routes.add(p)
                        j['missing'].append(p+' account verification failed before dispatch')
                        save()
                    return
                with store.db() as db:
                    lifecycle.validate(db,root,j['binding'])
                    if p=='claude' and not any(a.get('provider')=='claude' and a.get('diagnostic')=='native sign-in initialization completed' for a in j['calls']):
                        invocation['check_login']=principal
                    acct=lifecycle.account(db,p,principal)
                    project=m['project']
                    registered=db.execute('SELECT account FROM provider_projects WHERE project=? AND provider=?',(project,p)).fetchone()[0]
                    if registered not in (acct,lifecycle.account(db,p)):raise Refused('review login changed')
                    db.execute('UPDATE provider_projects SET account=? WHERE project=? AND provider=?',(acct,project,p))
                    peer_binding=j['binding']|dict(provider=p,account=acct,generation=lifecycle.uid(),request=payload['nonce'])
                    lifecycle.event(db,peer_binding,'INDEPENDENT_DISPATCH')
            with lock:
                if len(j['calls'])>=j['budget']-reserve:return
                if not (m.get('live') and phase=='reading') and phase in ('planning','reading') and any(x['phase'] in ('planning','reading') for x in j['calls']):return
                current=meter.settings()
                if digest(pack(current))!=j['budget_id']:raise Refused('budget changed, start a fresh review')
                try:hold=meter.reserve(store,m['project'],j['lineage'],p,choice['model'],estimate,invocation['reply_tokens'],current)
                except Refused as exc:
                    j['missing'].append(str(exc));save();return
                index=len(j['calls'])
                initial=dict(provider=p,batch=batch,binding=peer_binding,round=n,phase=phase,status='started',nonce=payload['nonce'],
                             requested_model=choice['preferred_model'],requested_effort=choice['preferred_effort'],
                             dispatched_model=None,dispatched_effort=None,fallback=choice['fallback'],role=role,tier=tier,
                             alternatives=sessions.estimate(p,estimate,0,0,0,False,True)|dict(selected='blind',expected_output=invocation['reply_tokens']),
                             estimated_input=estimate,input_target=inp,reply_target=invocation['reply_tokens'],reservation=hold,
                             actual_model='unverified',effective_effort='unverified',usage={})
                if choice['fallback'] and choice['fallback'] not in j['notices']:j['notices'].append(choice['fallback'])
                j['calls'].append(initial);save()
            def started(pid,td):
                with lock:
                    j['calls'][index].update(pid=pid,dispatched_model=choice['model'],dispatched_effort=choice['effort']);save()
            begin=time.time();track.delivered(j,p,payload);track.call(store,root,caller,j,p,n,role,attempt)
            try:
                if store.changes(root,m,store.settings(root),j['task'],j['scope']):
                    meter.reconcile(store,hold,p,choice['model'],dict(status='blocked: evidence changed'),current)
                    with lock:
                        j['calls'][index]['status']='blocked: evidence changed';save()
                    return
                meta,reply=adapter(p,payload,n,invocation,stop,store.state,started)
            except Exception:
                meter.reconcile(store,hold,p,choice['model'],dict(status='aborted'),current)
                raise
            meta['accounting']=meter.reconcile(store,hold,p,choice['model'],meta,current)
            meta.update(requested_model=choice['preferred_model'],requested_effort=choice['preferred_effort'])
            if meta.get('identity_conflict') or meta['status']=='blocked: provider metadata mismatch':
                disabled_routes.add(p);reply=None
                meta['status']='blocked: provider metadata mismatch'
            with lock:
                j['calls'][index]=initial|{'seconds':round(time.time()-begin,2)}|meta;save()
            track.call(store,root,caller,j,p,n,role,attempt,meta['status'],round(time.time()-begin,1))
            if reply:return reply
            if meta['status'] in ('blocked: model unavailable','blocked: effort rejected','blocked: provider metadata mismatch'):
                registry.read(providers=[p],refresh=True,rejected=(p,choice['model']))
                if attempt or p in disabled_routes or choice['fallback'] or any(meta.get('usage',{}).values()):break
                if p=='antigravity':break
                if not ((p=='claude' and math) or (p=='codex' and policy['codex_fallback'])):break
                rejected=True
                continue
            if meta['status']!='not connected' or any(meta.get('usage',{}).values()):
                disabled_routes.add(p);break
        disabled_routes.add(p)
    view=None;src=root;scope=j['scope'];observed=(None,{});texts={}
    try:
        with store.db() as db:lifecycle.validate(db,lifecycle.resolve_project(db,root)[0],j['binding'])
        save('collecting')
        if scope=='changes' and j.get('run'):
            s=staged.Scope(root,c,side='working');observed=(s,staged.changed_lines(s,s.blobs([o for x in s.changes for o in (s.base.get(x.get('was',x['path']),('',''))[1],s.now.get(x['path'],('',''))[1]) if o]))[0])
        if observed[0]:agreed(j,observed[0].identity,root)
        policy=j['policy']
        if scope=='talk':
            m=dict(project=j['binding']['project'],files={},ranges={});j['recommendation']='Opinions, not a check';save('independent');talk.produce(store,root,caller,j,ask,save);return
        if scope=='build':
            from . import builds
            m=dict(project=j['binding']['project'],files={},ranges={});j['selection']=routing.plan(j['mode'],registry.read(providers=j['seats']),j['seats'],j['model_overrides'],j['effort_overrides'],j['policy'],task=j['task'],tier=j['routing']['tier'])
            save('independent');builds.produce(store,root,caller,j,ask,save);j['recommendation']='Check and inspect this candidate before using it';save('complete');return
        if scope in ('staged','candidate'):
            # Every reader below gets a private copy of the staged content, so the working files cannot slip in.
            view=staged.view(root,c,scope,j.get('subject'));src=view.folder;c=view.settings;scope='changes';j['staged']=view.describe();observed=(view.scope,view.lines);agreed(j,view.scope.identity,root)
            if not view.scope.changes:raise Refused(staged.nothing('staged',view.scope.omitted) if j['scope']=='staged' else 'this candidate changes nothing')
        if j['scope']=='project':agreed(j,None,root)
        old=parent['manifest']['files'] if parent else None
        # Older running MCP hosts also launch a fresh worker from this release.
        policy=j['policy']
        specs=j.get('selectors',live.needs(j['task'],None))
        inferred=[]
        if j['scope']=='project' and not j['parent'] and not any(live.DOCUMENT.search(P(live.parse(v)[0]).name) for v in specs) and re.search(r'(?i)\b(?:phase|active|current|specification|requirements)\b',j['task']):
            with live.Resolver(src,c,j['task']) as discovery:
                inferred=[k for k in discovery.infer() if not any(k==live.parse(v)[0] or k.endswith('/'+live.parse(v)[0]) for v in specs)]
                if inferred:j['inferred']=inferred
            specs=specs+inferred
        if specs:
            with live.Resolver(src,c,j['task']) as resolver:
                resolver.collect(specs)
                if inferred:resolver.dirs=discovery.dirs
                if not resolver.errors and j['routing']['tier'] not in ('local','reading'):
                    resolver.context()
                for k in inferred:
                    if k in resolver.files:resolver.files[k]['priority']=1
                m=resolver.manifest(specs);m['project']=j['binding']['project']
                if observed[0]:resolver.diffs,m['removed']=staged.removals(observed[0],{x['path'] for x in resolver.requests})
                if view:m.update(staged=staged.mark(view.scope),subject=j.get('subject'))
                j['manifest']=m
                j['preflight']=dict(ready=False,errors=resolver.errors,task=j['task'],files=m['files'])
                if resolver.errors:
                    j['missing']+=[v['request']+' '+v['reason'] for v in resolver.errors]
                    raise Refused('mandatory evidence unavailable before dispatch')
                if j['recheck'] and not delta(parent['manifest'],m):raise Refused('recheck requires changed files')
                j['checks']=verify(resolver.texts,m['ranges'])+constants_checks(resolver.texts,m['ranges'])
                j['decisions']=[x for x in j['checks'] if isinstance(x,dict) and not x['passed']]
                if j['routing']['tier'] in ('local','reading'):
                    nodes={k:memory.describe(k,v) for k,v in resolver.texts.items() if k in m['ranges'] and v}
                    scoped=resolver.scoped_text()
                    j['local']=memory.local(j['task'],m,scoped,nodes,j['routing']['intent'])
                    if resolver.images:j['missing'].append('use project_evidence image for actual pixels')
                    if j['routing']['tier']=='local' or not re.search('summari|digest|interpret|semantic|compare',j['task'],re.I):
                        j['preflight']['ready']=True;j['recommendation']='Local evidence only'
                        save('partial' if j['missing'] else 'complete');return
                    participants=[caller]
                else:participants=j['seats']
                j['selection']=routing.plan(j['mode'],registry.read(providers=participants),participants,j['model_overrides'],j['effort_overrides'],j['policy'],task=j['task'],tier=j['routing']['tier'])
                for p in participants:
                    if p in c['disabled']:j['selection'][p]['blocked']='provider disabled'
                save()
                if j['routing']['tier']=='reading':
                    if resolver.images:raise Refused('image inspection requires a visual review')
                    parts=live.slices(resolver,resolver.requests,c['context_tokens']*3-4800)
                    if len(parts)>j['budget']:raise Refused('all source ranges exceed extraction call budget')
                    j['extraction']=[]
                    for rows,_ in parts:
                        blocks=[dict(path=v['path'],lines=[f'{n} {x}' for n,x in enumerate(v['lines'],v['first'])]) for v in rows]
                        result=ask(caller,dict(task=j['task'],evidence=dict(excerpts=blocks)),1,'reading')
                        if result:j['extraction']+=result['facts']
                        else:j['missing'].append('reader unavailable')
                    save('stale' if store.changes(root,m,store.settings(root),j['task'],j['scope']) else 'partial' if j['missing'] else 'complete')
                    return
                texts=resolver.texts
                live.review(resolver,j,participants,ask,save,stop,lambda:c if view else store.settings(root),group,synopsis)
                return
        m,ev,texts=snapshot(src,j['task'],scope,c,j['batch'],old)
        m['project']=j['binding']['project']
        if view:m.update(staged=staged.mark(view.scope),subject=j.get('subject'))
        j['manifest']=m
        if parent and not j['recheck'] and (m['snapshot']!=j['prior_snapshot'] or store.supplement_changes(root,parent['manifest'],c)):
            j['reason']='snapshot changed; start a fresh review'
            save('stale');return
        if j['recheck'] and not delta(parent['manifest'],m):raise Refused('recheck requires changed files')
        if j['recheck'] and len(m['ranges'])<len(delta(parent['manifest'],m)) and m['batches']>1:
            j['missing'].append('recheck covers only first change batch')
        if view:
            if view.scope.notes and not ev['excerpts']:raise Refused(('only file permissions changed, so there is no text for a reviewer: ' if all('executable' in n for n in view.scope.notes.values()) else 'no text changed, so there is nothing for a reviewer to read: ')+'; '.join(f'{p} {n}' for p,n in list(view.scope.notes.items())[:3]))
        if not ev['excerpts'] and not routing.difficult(j['task']) and j['routing']['tier']!='local':raise Refused('no eligible excerpts; select project scope or supply permitted text')
        j['checks']=[] if routing.difficult(j['task']) else verify(texts,m['ranges'])+constants_checks(texts,m['ranges'])
        j['decisions']=[x for x in j['checks'] if isinstance(x,dict) and not x['passed']]
        task=j['task']
        if str(root) in c['quant_roots']:
            task+=' Preserve the project\'s own safety rules and never enable live operations. Check look-ahead, leakage, costs and fair benchmarks separately from implementation. Use synthetic evidence only.'
        if parent:task+=' Prior verified checks: '+pack(parent['decisions'])[:650]
        elif not j['recheck'] and j.get('memory')!='none':
            with store.db() as db:
                prior=db.execute('SELECT data FROM jobs WHERE project=? AND phase=? AND id!=? ORDER BY updated DESC LIMIT 1',(m['project'],'complete',jid)).fetchone()
            if prior:
                last=json.loads(prior[0])
                if last['binding']['stream']==j['binding']['stream'] and (last.get('manifest') or {}).get('snapshot')==m['snapshot'] and last['decisions'] and not store.supplement_changes(root,last['manifest'],c):
                    task+=' Previous static checks at this exact snapshot: '+pack(last['decisions'])[:480]
        if j['recheck']:task+=' Recheck changed evidence against prior issues: '+pack([i['issue'] for i in parent['findings']])[:650]
        policy=routing.settings()
        if policy!=j['policy']:raise Refused('policy changed since scheduling')
        table=meter.settings()
        route=j['routing'];tier=route['tier']
        nodes,deps,invalid=memory.update(store,m,texts)
        original=ev
        j['counterfactuals']=memory.counterfactuals(texts,m['ranges'],j['checks'])
        if tier in ('local','reading'):
            j['local']=memory.local(task,m,texts,nodes,route['intent'])
            direct=(tier=='local' or (not re.search(r'\b(?:summari[sz]e|summary|synthesi[sz]e|compare versions|ambiguous extraction|semantic|interpret|digest)\b',task,re.I) and bool(j['local']['evidence'])))
            if direct:
                j['recommendation']='Use the cited local evidence in the initiating chat. No independent review requested.'
                j['stop_reason']='local evidence';j['routing']['route']='local';j['budget']=0
                if not j['local']['evidence'] and 'counts' not in j['local'] and 'diff' not in j['local']:j['missing'].append('no exact local excerpt, specify a symbol or path')
                save('partial' if j['missing'] else 'complete');return
        ev=memory.packet(ev,m,texts,nodes,deps,invalid,task,j['envelope'][0],route['impact']=='critical',old,parent['manifest'].get('line_digests',{}) if parent else {},planner=planner,change=j['scope'] in ('staged','changes','candidate'))
        left=m['selection'].get('left_out') or []
        if left:j['notices'].append(f"{len(left)} related files did not fit and were not shown: {', '.join(left[:5])}{' …' if len(left)>5 else ''}")
        unused=m['selection'].get('unused') or []
        if unused:j['notices'].append(f"{len(unused)} files are linked to the change but do not seem to use what changed, and were not shown: {', '.join(unused[:5])}{' …' if len(unused)>5 else ''}")
        if parent and not j['recheck']:
            ev['previous_claims']=[dict(path=f['path'],line=f['line'],issue=f['issue'][:140]) for f in parent.get('findings',[])[:4]]
        m['line_digests']={k:[digest(x)[:16] for x in texts[k]] for k in m['ranges'] if k in texts and len(texts[k])<=3000}
        participants=[caller] if tier=='reading' else j['seats']
        catalog=registry.read(providers=participants)
        selection=routing.plan(j['mode'],catalog,participants,j['model_overrides'],j['effort_overrides'],policy,task=j['task'],tier=tier)
        for p,choice in selection.items():
            if p in c['disabled']:choice['blocked']='disabled by user'
            if p in disabled_routes:choice['blocked']='prior identity conflict in this review'
        j['selection']=selection
        direct_size=(len(pack(original).encode())+2)//3+850
        focused=(len(pack(ev).encode())+2)//3+850
        reader=None
        if tier=='reading':reader=selection[caller]
        elif direct_size>j['envelope'][0] and focused>j['envelope'][0] and not parent and len(participants)==1:
            # Optional compression stays in the only already authorized peer's pool.
            p=participants[0]
            reader=routing.choose(p,j['mode'],catalog[p],policy,{}, {},task=j['task'],tier='reading')
        j['forecast']=meter.forecast(table,[] if tier=='reading' else list(selection.values()),reader,direct_size,focused,j['envelope'][1])
        if reader and tier!='reading' and optimization.enabled('compression',caller,route['domain'],j['mode']):
            mandatory={k for k,x in m['files'].items() if x['state'] and x['state']!=['file']}|set(m['selection']['related'])
            narrow=memory.narrow(ev,nodes,mandatory)
            # Compare against the locally filtered direct packet, never against the raw corpus.
            estimate=850+(len(pack(narrow).encode())+2)//3+550
            j['forecast']=meter.forecast(table,list(selection.values()),reader,focused,estimate,j['envelope'][1])
            reserve=len(participants)*(2 if j['debate'] else 1)
            if (j['forecast']['compression_pays'] and j['budget']>reserve and not j['model_overrides'] and not j['effort_overrides']
                and route['impact']!='critical' and not routing.math_part(task) and not selection[p].get('blocked')
                and not any(SHORTENED in f.get('changes','') for f in ev['excerpts'])):
                saved=set(disabled_routes)
                extracted=ask(p,dict(task=j['task'],evidence=ev),1,'reading',reserve=reserve)
                if extracted and extracted.get('facts'):
                    compressed=memory.narrow(ev,nodes,mandatory,extracted['facts'])
                    if compressed['excerpts'] and len(pack(compressed))<len(pack(ev)):
                        ev=compressed;m['ranges']=memory.covered(ev)
                        j['reader_selection']='validated original line locations retained'
                elif j['calls'] and not j['calls'][-1].get('identity_conflict') and j['calls'][-1]['status'] in ('blocked: model unavailable','malformed or wrong nonce','invalid reader citation','rejected: invalid response schema','rejected: wrong round stance','rejected: invalid provider event stream'):
                    disabled_routes.intersection_update(saved)
                    j['notices'].append('failed optional reader, local filtering retained')
        if tier=='reading':
            def finish_reader():
                if not optimization.settings()['reader']:
                    j['missing'].append('model extraction switched off, local evidence only');return
                if reader.get('blocked'):
                    j['missing'].append(reader['blocked']);return
                if not ev['excerpts']:j['missing'].append('empty extraction packet');return
                # Never reuse facts without both a verified model and an authorization namespace.
                auth=registry.authorization(caller)
                key=memory.fact_key(m,caller,reader,j['task'],policy,ev,auth)
                cached=memory.facts(store,m,texts,key) if auth and not route['fresh'] else None
                if cached:
                    j['extraction']=cached;j['reused']='verified citations revalidated locally';return
                result=ask(caller,dict(task=j['task'],evidence=ev),1,'reading')
                if not result or not result.get('facts'):
                    j['missing'].append('reader unavailable or no validated citations, local evidence only');return
                data=result['facts'];meta=j['calls'][-1]
                if auth and meta.get('actual_model')==reader['model']:
                    j['extraction']=memory.facts(store,m,texts,key,data,deps)
                else:j['extraction']=data
            save('reading')
            finish_reader()
            j['recommendation']='Use verified source locations for a summary. No independent verdict.'
            j['stop_reason']='extraction complete'
            save('stale' if delta(m,snapshot(src,task,scope,c,j['batch'])[0]) else 'partial' if j['missing'] else 'complete');return
        compiled=brief.compile_packet(j['task'],route,m,ev,caller,j['seats'])
        j['planning']='deterministic'
        if (not parent and not j['fix'] and not j['model_overrides'] and not j['effort_overrides']
             and not j['calls'] and not j['recheck'] and not j['debate'] and route['impact']!='critical'
             and len(compiled['optional'])>3 and len(compiled['goals'])>1
             and optimization.enabled('planner',caller,route['domain'],j['mode'])):
            catalog_input=brief.planning_input(j['task'],route,compiled)
            if len(pack(catalog_input).encode())<3500 and len(j['seats'])<j['budget']:
                save('planning')
                proposed=ask(caller,dict(catalog=catalog_input),1,'planning',reserve=len(j['seats']))
                if proposed:
                    compiled=brief.compile_packet(j['task'],route,m,ev,caller,j['seats'],proposed)
                    j['planning']='validated low effort selection'
                else:j['notices'].append('optional planner unavailable, retained deterministic plan')
        j['coverage_table']=compiled['goals']
        j['evidence_ids']=compiled['catalog']
        j['briefs']=compiled['briefs']
        j['coordinator']['brief']=compiled['briefs'][caller]
        math_clause=routing.math_part(j['task'])
        mixed=bool(math_clause and math_clause!=j['task'] and 'claude' in j['seats'] and not j['recheck'])
        j['notices']+=[x['fallback'] for x in selection.values() if x.get('fallback')]
        responders=[p for p in j['seats'] if not selection[p].get('blocked')]
        missing=[p+' '+v['blocked'] for p,v in selection.items() if 'blocked' in v]
        latest={};incomplete=bool(missing);checked=set()
        extra_text={};retried=set()
        # A later round would show each reviewer what the others said, so a blind review has only the first.
        stages=('independent',) if j['recheck'] or j.get('blind') or j['mode']=='quick' and not j['debate'] else ('independent','challenge','resolution')
        j['stop_reason']='mode complete'
        save()
        prior_paths=set();prior_lines={}
        for n,phase in enumerate(stages,1):
            if not responders:break
            if stop():break
            if n>1 and (j['recheck'] or not latest):break
            requests=[]
            for r in latest.values():
                for q in r['requests']:
                    pair=(q['path'],q['line'])
                    if q['path'] in m['files'] and pair not in checked:
                        requests.append(q);checked.add(pair)
            material=routing.dispute(latest,j['decisions'])
            if n==2 and not (j['debate'] or requests or material or any(f['kind'] in ('hypothesis','unresolved') for r in latest.values() for f in r['findings'])):
                j['stop_reason']='no material claims';break
            if n==3:
                sets=[{(f['path'],f['line'],f['severity']) for f in v['findings']} for v in latest.values()]
                disputed=set.union(*sets)-set.intersection(*sets) if sets else set()
                if not material:
                    j['stop_reason']='converged';break
                for path,line,_ in sorted(disputed):
                    if (path,line) not in checked and path in m['files']:
                        requests.append(dict(path=path,line=line));checked.add((path,line))
                if not requests and material and not disputed:
                    requests=[dict(path=f['path'],line=f['line']) for r in latest.values() for f in r['findings'][:1] if f['path'] in m['files']]
                if not requests:
                    j['stop_reason']='no additional evidence';break
            if len(j['calls'])+len(responders)>j['budget']:
                j['missing'].append('round budget exhausted');j['stop_reason']='budget exhausted';incomplete=True;break
            save(phase)
            if n>1:
                fresh,extra,_=snapshot(src,task,scope,c,requested=requests)
                if delta(m,fresh):save('stale');return
                for k,v in fresh['ranges'].items():m['ranges'].setdefault(k,[]).extend(v)
                if requests and not extra['excerpts']:j['missing'].append('requested evidence unavailable')
                snippets=routing.compact(ev,latest,extra['excerpts'],3200)
                if n==3 and not any(x['path'] not in prior_paths or any(line not in prior_lines.get(x['path'],set()) for line in x['lines']) for x in snippets):
                    j['stop_reason']='no new evidence, preserve dissent';break
                prior_paths={x['path'] for x in snippets}
                prior_lines={x['path']:set(x['lines']) for x in snippets}
            def build(p):
                if routing.difficult(j['task']):
                    obj=dict(task=j['task'],evidence={'excerpts':[]},brief={'snapshot':m['snapshot'],'focus':compiled['briefs'][p]['focus']})
                    if n>1:obj.update(own=synopsis(latest[p]),others=[synopsis(v) for k,v in latest.items() if k!=p])
                    return obj
                obj=dict(task=j['task'],**brief.deliver(compiled,p,ev))
                if n==1 and j.get('project_facts'):obj['project_facts']=j['project_facts']
                if task!=j['task']:obj['context']=task[len(j['task']):]
                if n>1:
                    obj.update(own=synopsis(latest[p]),others=[synopsis(v) for k,v in latest.items() if k!=p],
                               coordinator=j['assessment'],checks=(j['decisions']+j['checks'])[:10])
                    obj['requested']=[x['path'] for x in extra['excerpts']]
                    obj['evidence']={'excerpts':list(snippets)}
                    while len(pack(obj).encode())>c['context_tokens']*3-2200 and obj['evidence']['excerpts']:obj['evidence']['excerpts'].pop()
                    if j.get('math_review'):obj['math_check']=j['math_review']
                    obj['disputed_claims']=routing.contrary(latest,p)
                    if n==2:obj['check_solutions']='Re-evaluate proposed corrections and one alternative against the requirement.'
                    if n==3:
                        obj.pop('others',None);obj.pop('coordinator',None)
                        obj['disputed_claims']=[x for x in obj['disputed_claims'] if any(tuple(x['location'])==item[:2] for item in disputed)]
                return obj
            with concurrent.futures.ThreadPoolExecutor(max_workers=c['parallel']) as pool:
                waiting={p:pool.submit(ask,p,build(p),n,phase,material,None,len(responders) if n==1 and j['debate'] and not j['recheck'] else 0) for p in responders}
                received={p:f.result() for p,f in waiting.items()}
            j['rounds'].append({p:r for p,r in received.items() if r})
            if n==1 and mixed and received.get('claude') and len(j['calls'])+(len(responders) if j['debate'] else 0)<j['budget']:
                # A separate, self-contained question. Never forward project excerpts or the coding debate to Fable.
                math_answer=ask('claude',dict(task=math_clause,evidence={'excerpts':[]}),1,'independent',False,math_clause,len(responders) if j['debate'] else 0)
                if math_answer:
                    j['math_review']={k:math_answer[k] for k in ['verdict','assumptions','counterexample','falsifier','uncertainty']}
                else:
                    j['missing'].append('math subproblem unavailable');incomplete=True
            elif n==1 and mixed and received.get('claude'):
                j['missing'].append('no remaining math call budget');incomplete=True
            for p,r in received.items():
                if not r:
                    missing.append(f'{p} round {n}');incomplete=True;continue
                if r['stance'] in ('withdraw','revise') and p in latest:
                    j['dismissed']+=[dict(author=p,issue=f['issue'],stance=r['stance']) for f in latest[p]['findings'] if not any(x['issue']==f['issue'] for x in r['findings'])]
                # A general review can ask for evidence outside its heuristic snapshot.
                # Keep a separate live manifest so snapshot comparisons stay meaningful.
                def unsafe_request(q):
                    return '..' in P(q['path']).parts or P(q['path']).is_absolute()
                if any(map(unsafe_request,r['requests'])):
                    j['notices'].append(p+' rejected unsafe path request')
                    r=r|dict(requests=[q for q in r['requests'] if not unsafe_request(q)])
                for turn in (2,3):
                    queries=[q for q in live.recovery_requests(r) if q['path'] not in m['files'] or re.search(r'(?i)\bBLOCKED\b',r['verdict'])]
                    if not queries:break
                    fresh=[q for q in queries if (p,q['path'],q['line']) not in retried]
                    if p in c['disabled'] or not fresh or stop() or len(j['calls'])>=j['budget']:
                        j['missing'].append(p+' evidence request unresolved or budget exhausted');incomplete=True;break
                    retried.update((p,q['path'],q['line']) for q in fresh)
                    with live.Resolver(src,c,j['task']) as reader:
                        items,errors=live.recover(reader,fresh)
                        j.setdefault('recovery',[]).append(dict(provider=p,requests=fresh,errors=errors))
                        for err in errors:
                            j['missing'].append(p+' '+err)
                            if 'unsafe, private or noncanonical' not in err:incomplete=True
                        if not items:break
                        if store.changes(root,m,store.settings(root),j['task'],j['scope']):save('stale');return
                        rows=[v for v in items if 'path' in v]
                        parts=live.slices(reader,rows,c['context_tokens']*3-6000) if rows else [([],[])]
                        if len(parts)!=1:
                            j['missing'].append(p+' recovery exceeds context budget');incomplete=True;break
                        sources,images=parts[0]
                        obj=live.packet(j['task'],sources,images,1,1,reader.files,synopsis(r))
                        obj['discovery']=[v['catalog'] for v in items if 'catalog' in v]
                        obj['scope']='Continue independently using the extra evidence you requested. Return your updated findings.'
                        current=reader.manifest([])
                        if 'supplement' in m:
                            prev=m['supplement']
                            for key in ('files','watches','discovery'):prev[key].update(current[key])
                            for k,v in current['ranges'].items():prev['ranges'].setdefault(k,[]).extend(v)
                            prev['required']+=current['required']
                            prev['inventory']=len(prev['files'])
                            prev['snapshot']=digest(pack([prev['files'],prev['required'],prev['policy']]))
                        else:m['supplement']=current
                        extra_text.update(reader.texts)
                        reply=ask(p,obj,turn,'resolution')
                        if not reply:
                            j['missing'].append(p+' recovery unavailable');incomplete=True;break
                        r=reply;j['rounds'].append({p:r})
                if re.search(r'(?i)\bBLOCKED\b',r['verdict']) or any(q['path'] not in m['files'] for q in r['requests']):
                    j['missing'].append(p+' unresolved evidence');incomplete=True
                latest[p]=r
            responders=[p for p,r in received.items() if r]
            save()
            if not responders:break
        j['missing']+=missing
        if routing.dispute(latest,j['decisions']):j['unresolved'].append(dict(reason='remaining material dispute, see minority evidence'))
        if m['batches']>1:j['missing'].append('bounded coverage, inspect additional component batches');incomplete=True
        if stop():
            save('cancelled' if time.time()<j['deadline'] else 'interrupted');return
        save('checking')
        if j['missing'] and any('unavailable' in v for v in j['missing']):incomplete=True
        current=snapshot(src,j['task'],scope,c if view else store.settings(root),j['batch'],refresh=m)[0]
        combined=m
        if m.get('supplement'):
            sup=m['supplement']
            combined=m|dict(files=m['files']|sup['files'],ranges={k:list(v) for k,v in m['ranges'].items()})
            for k,spans in sup['ranges'].items():combined['ranges'].setdefault(k,[]).extend(spans)
        j['findings']=group(latest,combined,texts|extra_text)
        for item in j['findings']:
            loc=item['path'],item['line']
            checks=[d for d in j['decisions'] if (d['source'],d['line'])==loc]
            contrary=[r['counterexample'] for p,r in latest.items() if p in item['authors']]
            state=m['files'].get(loc[0],{}).get('state',[])
            item.update(requirement=j['task'][:250],trigger=checks[0]['argument'] if checks else item['test'],contrary=contrary,
                        origin='pre-existing' if loc[0] in m['files'] and not state and m['head'] else 'unverified change origin')
            if checks:item['verification']='static assertion violated at cited location'
        j['findings'].sort(key=lambda x:not x['verification'].startswith('static'))
        for p,r in latest.items():
            for finding in r['findings']:
                if finding['path'] not in combined['files']:j['missing'].append(p+' cited an unavailable path')
        j['peer_positions']={p:synopsis(r) for p,r in latest.items()}
        j['unresolved']+=[dict(author=p,uncertainty=r['uncertainty'],counterexample=r['counterexample'],falsifier=r['falsifier']) for p,r in latest.items() if r['uncertainty'] or r['requests']]
        remaining=[q for v in latest.values() for q in v['requests'] if q['path'] in m['files']]
        if remaining:
            j['retrieved']=[dict(path=q['path'],line=q['line'],available=1<=q['line']<=len(texts[q['path']])) for q in remaining]
            if any(not q['available'] for q in j['retrieved']):
                j['missing'].append('requested line outside available source');incomplete=True
        j['handoff']=dict(job=j['job'],snapshot=m['snapshot'],evidence=list(j['evidence_ids']),verified=j['decisions'][:5],
                          changed_assumptions=[a['stance'] for a in j['dismissed']],questions=j['unresolved'][:4])
        j['reconsider']='Reassess the recorded opinion against cited lines, falsifiers and checks. Record corrections in the initiating chat. No project code executed.'
        j['recommendation']='Address failed static assertions first' if j['decisions'] else ('Verify the highest-impact cited claims before editing' if j['findings'] else 'No supported findings in covered material' if latest else 'No validated reviewer response')
        save('stale' if delta(m,current) or store.supplement_changes(root,m,store.settings(root)) else 'blocked' if not latest else 'partial' if incomplete else 'complete')
    except Exception as exc:
        j['reason']=str(exc) if isinstance(exc,Refused) else type(exc).__name__
        if j['scope']=='candidate' and not j['calls']:
            from . import builds
            with contextlib.suppress(Refused,OSError,KeyError):builds.unused(store,j['binding']['project'],j['subject']['id'])
        end='cancelled' if stop() else 'blocked' if isinstance(exc,Refused) else 'failed'
        for left in (2,1,0):          # the end of a review has to be written down, or everyone waits for it
            try:save(end);break
            except sqlite3.OperationalError:
                if not left:raise
    finally:
        stop_event.set()
        if j.get('run'):
            phase=j['events'][-1][0]
            with contextlib.suppress(Refused):track.finished(store,root,caller,j,phase if phase in FINAL else 'interrupted',*observed,texts=texts)
        if view:view.close()

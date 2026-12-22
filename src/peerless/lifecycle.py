"""Transactional project ownership and bounded, explicit memory. No active project singleton."""
import json, os, re, subprocess, time, uuid
from pathlib import Path
from .evidence import PROVIDERS, Refused, boundary, git, config, digest, on_disk, pack, root_of, scrub, eligible, repository

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, fingerprint TEXT UNIQUE, path TEXT, workspace TEXT UNIQUE, archived INT, created REAL);
CREATE TABLE IF NOT EXISTS project_aliases(project TEXT,path TEXT,seen REAL,PRIMARY KEY(project,path));
CREATE TABLE IF NOT EXISTS workspaces(id TEXT PRIMARY KEY,project TEXT UNIQUE,stamp TEXT);
CREATE TABLE IF NOT EXISTS worktrees(project TEXT PRIMARY KEY,marker TEXT,kind TEXT);
CREATE TABLE IF NOT EXISTS provider_accounts(id TEXT PRIMARY KEY,provider TEXT,principal TEXT,UNIQUE(provider,principal));
CREATE TABLE IF NOT EXISTS provider_projects(project TEXT,provider TEXT,account TEXT,native TEXT,PRIMARY KEY(project,provider));
CREATE TABLE IF NOT EXISTS host_connections(id TEXT PRIMARY KEY,project TEXT,workspace TEXT,provider TEXT,account TEXT,stream TEXT,previous TEXT,seen REAL);
CREATE TABLE IF NOT EXISTS workstreams(id TEXT PRIMARY KEY,project TEXT,label TEXT,parent TEXT,created REAL);
CREATE UNIQUE INDEX IF NOT EXISTS general ON workstreams(project) WHERE parent IS NULL;
CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY,project TEXT,stream TEXT,provider TEXT,UNIQUE(stream,provider));
CREATE TABLE IF NOT EXISTS session_generations(id TEXT PRIMARY KEY,project TEXT,conversation TEXT,account TEXT,active INT,native TEXT,kind TEXT,lease REAL,owner TEXT,context INT,updated REAL,dependencies TEXT,seen TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS current_generation ON session_generations(conversation) WHERE active=1;
CREATE UNIQUE INDEX IF NOT EXISTS native_owner ON session_generations(account,native) WHERE native IS NOT NULL;
CREATE TABLE IF NOT EXISTS memory_records(id TEXT PRIMARY KEY,project TEXT,stream TEXT,kind TEXT,body TEXT,author TEXT,created REAL,provenance TEXT,verification TEXT,refs TEXT,dependencies TEXT,superseded_by TEXT,expires REAL);
CREATE VIRTUAL TABLE IF NOT EXISTS knowledge USING fts5(id UNINDEXED,project UNINDEXED,body);
CREATE TABLE IF NOT EXISTS tasks(id TEXT PRIMARY KEY,project TEXT,stream TEXT,state TEXT,updated REAL);
CREATE TABLE IF NOT EXISTS learning(project TEXT,id TEXT,kind TEXT,data TEXT,created REAL,expires REAL,PRIMARY KEY(project,id));
CREATE TABLE IF NOT EXISTS handoffs(id TEXT PRIMARY KEY,project TEXT,stream TEXT,author TEXT,target TEXT,created REAL);
CREATE TABLE IF NOT EXISTS file_snapshots(project TEXT,path TEXT,sha TEXT,tiles TEXT,updated REAL,PRIMARY KEY(project,path));
CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY,project TEXT,sha TEXT,kind TEXT,UNIQUE(project,sha,kind));
CREATE TABLE IF NOT EXISTS review_results(id TEXT PRIMARY KEY,project TEXT,stream TEXT,state TEXT,snapshot TEXT,created REAL);
CREATE TABLE IF NOT EXISTS usage_events(id TEXT PRIMARY KEY,project TEXT,request TEXT,provider TEXT,receipt TEXT,created REAL);
CREATE TABLE IF NOT EXISTS operation_log(id TEXT PRIMARY KEY,project TEXT,workspace TEXT,host TEXT,provider TEXT,account TEXT,stream TEXT,generation TEXT,request TEXT,event TEXT,created REAL);
CREATE TABLE IF NOT EXISTS turn_requests(project TEXT,request TEXT,generation TEXT,status TEXT,PRIMARY KEY(project,request));
"""
def uid():
    return str(uuid.uuid4())

def init(db):
    for stmt in SCHEMA.split(';'):
        if stmt.strip():db.execute(stmt)
    now=time.time()
    db.execute('DELETE FROM knowledge WHERE id IN (SELECT id FROM memory_records WHERE expires<? AND body!=?)',(now,''))
    cutoff=now-86400*config()['retention_days']
    for row in db.execute('SELECT * FROM session_generations WHERE active=1 AND native IS NOT NULL AND owner IS NULL AND updated<?',(cutoff,)).fetchall():
        rollover(db,row,'expired')
    db.execute('DELETE FROM file_snapshots WHERE updated<?',(cutoff,))
    db.execute("UPDATE memory_records SET body='',verification='expired' WHERE expires<? AND body!=''",(now,))
    for table in ('operation_log','usage_events','review_results'):
        db.execute('DELETE FROM '+table+' WHERE created<?',(now-86400*config()['retention_days'],))
    db.execute('DELETE FROM learning WHERE expires<?',(now,))

def file_id(path):
    st=path.stat(follow_symlinks=False)
    birth=getattr(st,'st_birthtime_ns',getattr(st,'st_birthtime',None))
    if birth is None:raise Refused('stable filesystem birth identity unavailable')
    return [st.st_dev,st.st_ino,birth]

def mark(root):
    root_of(root)
    marker=root/'.git'
    if marker.is_symlink():raise Refused('unsafe Git marker')
    kind='directory'
    git_id=[]
    if marker.exists():
        repository(root)
        kind='git' if marker.is_dir() else 'worktree'
        git_id=[file_id(marker)]
        if marker.is_file():
            path=Path(marker.read_text().strip().removeprefix('gitdir: '))
            git_id.append(file_id(path))
    return digest(pack([file_id(root),git_id])),digest(pack(git_id)),kind

def safe(text,limit=900):
    if not isinstance(text,str) or not text.strip() or len(text)>limit or scrub(text)[1] or '\0' in text:
        raise Refused('short sanitized project note required')
    return text.strip()

def event(db,b,name):
    db.execute('INSERT INTO operation_log VALUES(?,?,?,?,?,?,?,?,?,?,?)',
        (uid(),*(b[k] for k in ['project','workspace','host','provider','account','stream','generation','request']),name,time.time()))

def account(db,p,principal=None):
    if p not in PROVIDERS:raise Refused('unknown provider')
    principal=principal or digest('local profile '+str(os.getuid())+p)
    db.execute('INSERT OR IGNORE INTO provider_accounts VALUES(?,?,?)',(uid(),p,principal))
    return db.execute('SELECT id FROM provider_accounts WHERE provider=? AND principal=?',(p,principal)).fetchone()[0]

def generation(db,stream,p):
    result=db.execute('SELECT g.*,c.provider FROM session_generations g JOIN conversations c ON c.id=g.conversation AND c.project=g.project WHERE c.stream=? AND c.provider=? AND g.active=1',(stream,p)).fetchone()
    if not result:raise Refused('no active conversation in scope')
    return dict(result)

def spawn(db,project,conversation,acct):
    new=uid()
    db.execute('INSERT INTO session_generations VALUES(?,?,?,?,1,NULL,?,0,NULL,0,?,?,?)',
               (new,project,conversation,acct,'deferred',time.time(),'{}','[]'))
    return new

def rollover(db,g,reason='archived'):
    if g['lease']>time.time():raise Refused('working session is leased')
    if db.execute('UPDATE session_generations SET active=0,kind=?,owner=NULL,lease=0 WHERE id=? AND active=1',(reason,g['id'])).rowcount!=1:
        raise Refused('generation changed')
    return spawn(db,g['project'],g['conversation'],g['account'])

def initialize_provider_sessions(db,project,stream):
    for p in PROVIDERS:
        a=account(db,p)
        db.execute('INSERT OR IGNORE INTO provider_projects VALUES(?,?,?,NULL)',(project,p,a))
        a=db.execute('SELECT account FROM provider_projects WHERE project=? AND provider=?',(project,p)).fetchone()[0]
        c=uid()
        if db.execute('INSERT OR IGNORE INTO conversations VALUES(?,?,?,?)',(c,project,stream,p)).rowcount:
            spawn(db,project,c,a)

def create_workstream(db,project,label='general',parent=None):
    sid=uid()
    db.execute('INSERT INTO workstreams VALUES(?,?,?,?,?)',(sid,project,safe(label,100),parent,time.time()))
    initialize_provider_sessions(db,project,sid)
    return sid

def create_project(db,root,identity,nested=False):
    fp,marker,kind=identity
    # 'folder': part of a larger repository or project. It has its own memory, but the parent may still
    # read its files. Independent folders ('directory') and repositories are also hidden from a parent.
    if kind=='directory' and not nested and (repository(root) or any(db.execute('SELECT 1 FROM projects WHERE path=?',(str(x),)).fetchone() for x in root.parents)):kind='folder'
    project=uid()
    workspace=uid()
    db.execute('INSERT INTO projects VALUES(?,?,?,?,0,?)',(project,fp,str(root),workspace,time.time()))
    db.execute('INSERT INTO workspaces VALUES(?,?,?)',(workspace,project,''))
    db.execute('INSERT INTO worktrees VALUES(?,?,?)',(project,marker,kind))
    create_workstream(db,project)
    return db.execute('SELECT * FROM projects WHERE id=?',(project,)).fetchone()

def resolve_project(db,path,nested=False):
    """The opened folder is the project. Never climb to a parent folder or an enclosing repository."""
    root=root_of(path)
    identity=mark(root)
    return root,db.execute('SELECT * FROM projects WHERE fingerprint=?',(identity[0],)).fetchone(),identity

def resume_workstream(db,project,host,requested=''):
    general=db.execute('SELECT id FROM workstreams WHERE project=? AND parent IS NULL',(project,)).fetchone()[0]
    active=db.execute("SELECT DISTINCT t.stream FROM tasks t JOIN memory_records m ON m.id=t.id WHERE t.project=? AND t.state='active' AND m.superseded_by IS NULL AND m.expires>?",(project,time.time())).fetchall()
    stream=requested or (host and host['stream']) or (active[0][0] if len(active)==1 else general)
    if not db.execute('SELECT 1 FROM workstreams WHERE project=? AND id=?',(project,stream)).fetchone():
        raise Refused('unknown or unrelated workstream')
    return stream

ROOTED='mcp-roots:'
def bind_workspace(db,row,p,connection,stream='',request=''):
    project=row['id']
    local=account(db,p)
    # Hosts that report their workspace roots are authorized per call, so each workspace gets its own
    # binding (desktop apps reuse one server across folders). Other hosts stay pinned to one workspace.
    if connection and connection.startswith(ROOTED):connection+=':'+project
    host=digest(pack([local,p,connection or 'cli:'+project]))
    prior=db.execute('SELECT * FROM host_connections WHERE id=?',(host,)).fetchone()
    if prior and (prior['project']!=project or prior['workspace']!=row['workspace'] or prior['account']!=local):
        raise Refused('This host connection already contains another workspace. Open a clean chat or reconnect. No history transferred.')
    sid=resume_workstream(db,project,prior,stream)
    previous=prior['stream'] if prior and prior['stream']!=sid else prior['previous'] if prior else None
    db.execute('INSERT OR REPLACE INTO host_connections VALUES(?,?,?,?,?,?,?,?)',
               (host,project,row['workspace'],p,local,sid,previous,time.time()))
    return dict(project=project,workspace=row['workspace'],host=host,provider=p,account=local,stream=sid,
                generation=generation(db,sid,p)['id'],request=request or uid())

def validate(db,root,b):
    row=db.execute('SELECT * FROM projects WHERE id=? AND archived=0',(b['project'],)).fetchone()
    if not row or mark(root)[0]!=row['fingerprint'] or str(root)!=row['path'] or row['workspace']!=b['workspace']:
        raise Refused('workspace changed or archived')
    host=db.execute('SELECT * FROM host_connections WHERE id=?',(b['host'],)).fetchone()
    if not host or any(host[k]!=b[k] for k in ('provider','project','workspace','stream','account')) or host['account']!=account(db,b['provider']):
        raise Refused('host binding changed')
    if generation(db,b['stream'],b['provider'])['id']!=b['generation'] or not b['request']:
        raise Refused('session generation changed')

def recover_project(db,project):
    db.execute('UPDATE projects SET archived=0 WHERE id=?',(project,))

def open_project(db,path,p,connection='',*,nested=False,stream='',request='',reopen=True,create=True):
    root,row,identity=resolve_project(db,path,nested)
    # Initializing Git in a registered, previously non-Git directory keeps its identity.
    # A different repository marker after that always gets a distinct project.
    if row is None and identity[2]=='git':
        prior=digest(pack([file_id(root),[]]))
        candidate=db.execute('SELECT * FROM projects WHERE fingerprint=? AND path=?',(prior,str(root))).fetchone()
        if candidate:
            idle(db,candidate['id'])
            db.execute('UPDATE projects SET fingerprint=? WHERE id=?',(identity[0],candidate['id']))
            db.execute('UPDATE worktrees SET marker=?,kind=? WHERE project=?',(identity[1],identity[2],candidate['id']))
            row=db.execute('SELECT * FROM projects WHERE id=?',(candidate['id'],)).fetchone()
    new=row is None
    if new:
        if not create:raise Refused('no registered workspace')
        row=create_project(db,root,identity,nested)
    promoted=nested and not new and db.execute("UPDATE worktrees SET kind='directory' WHERE project=? AND kind='folder'",(row['id'],)).rowcount
    project=row['id']
    if promoted or new and (nested or identity[2]!='directory'):
        for parent in root.parents:
            try:fp=mark(parent)[0]
            except Refused:break
            container=db.execute('SELECT id FROM projects WHERE fingerprint=?',(fp,)).fetchone()
            if container:idle(db,container[0])          # every enclosing project is about to lose this folder
    if row['archived']:
        if not reopen:raise Refused('project archived')
        recover_project(db,project)
    moved=row['path']!=str(root)
    if moved:db.execute('UPDATE projects SET path=? WHERE id=?',(str(root),project))
    db.execute('INSERT OR REPLACE INTO project_aliases VALUES(?,?,?)',(project,str(root),time.time()))
    b=bind_workspace(db,row,p,connection,stream,request)
    validate(db,root,b)
    if new:
        event(db,b,'PROJECT_CREATED')
        for peer in PROVIDERS:
            g=generation(db,b['stream'],peer)
            event(db,b|dict(provider=peer,account=g['account'],generation=g['id']),'SESSION_CREATED')
    if moved:event(db,b,'PROJECT_MOVED')
    stamp=digest(pack([root.stat().st_mtime_ns,(root/'.git').stat().st_mtime_ns if (root/'.git').exists() else 0]))
    if db.execute('UPDATE workspaces SET stamp=? WHERE id=? AND stamp!=?',(stamp,row['workspace'],stamp)).rowcount:event(db,b,'WORKSPACE_CHANGED')
    if new or moved or not db.execute("SELECT 1 FROM operation_log WHERE host=? AND project=? AND event='PROJECT_OPENED' AND created>? LIMIT 1",(b['host'],project,time.time()-60)).fetchone():
        event(db,b,'PROJECT_OPENED')
    return root,b

def idle(db,project):
    if db.execute('SELECT 1 FROM jobs WHERE project=? AND lease>?',(project,time.time())).fetchone() or db.execute(
        'SELECT 1 FROM session_generations WHERE project=? AND lease>?',(project,time.time())).fetchone():
        raise Refused('project in use')

def archive_project(db,b):
    idle(db,b['project'])
    db.execute('UPDATE projects SET archived=1 WHERE id=?',(b['project'],))
    event(db,b,'PROJECT_ARCHIVED')

def forget_project(db,b):
    project=b['project']
    idle(db,project)
    ids=[r[0] for r in db.execute('SELECT id FROM session_generations WHERE project=?',(project,))]
    for table in ('knowledge','tasks','memory_records','handoffs','evidence','file_snapshots','review_results','usage_events',
                  'turn_requests','operation_log','conversations','session_generations','workstreams','workspaces','project_aliases',
                  'host_connections','worktrees','provider_projects','symbols','facts','jobs','learning','events','runs','commands','allowed'):
        db.execute('DELETE FROM '+table+' WHERE project=?',(project,))
    db.execute("UPDATE allowance SET project='',family='' WHERE project=?",(project,))
    db.execute('DELETE FROM projects WHERE id=?',(project,))
    return ids

CATEGORIES={'instruction','architecture','component','decision','rejected','task','completed','defect','evidence','history','checkpoint','handoff'}
SHARED={'instruction','architecture','component','decision','rejected','defect','evidence'}
FACT_KINDS=('handoff',)     # default facts: open handoffs plus activity and changes; notes and decisions only with full memory
AI_TRAILERS={'claude':'claude','anthropic':'claude','codex':'codex','openai':'codex','chatgpt':'codex','gemini':'antigravity','antigravity':'antigravity','google':'antigravity'}
def asks_blind(task):
    """A blind review was asked for in words. Text about blind users is not that."""
    return bool(re.search(r"\bblind\b(?!\s+(?:users?|people|persons?|readers?|visitors?|customers?))|\bfresh eyes\b",task or '',re.I))
def memory_level(task,requested='auto'):
    """'none' unless the user asks: 'facts' and 'full' add recent commit messages, names of changed files and notes to what is sent.
    A request may ask in words, but only by naming project memory. "Free all memory on exit" is about the code."""
    if requested not in ('auto','none','facts','full'):raise Refused('memory must be facts, full or none')
    if requested!='auto':return requested
    text=(task or '').lower()
    # Exclusions win: "blind review, without the full project memory" must never share more.
    if re.search(r'\bblind\b|\bfresh eyes\b|\b(?:without|no|not|exclude|excluding|ignore|skip)\b[^.;]{0,30}\b(?:memory|decisions|notes)\b',text):return 'none'
    m=re.search(r'\bwith (?:the |our |all )?(full |complete )?(?:peerless )?project (memory|decisions|notes)(?=\s*(?:[.,;:!?)]|$))',text)          # and nothing after it: 'the page with project notes sidebar' is about the code
    return 'none' if not m else 'full' if m[1] or m[2]!='memory' else 'facts'
FACT_BYTES=2400
def fit_facts(facts,limit=FACT_BYTES):
    """Drop the least useful items until the packed UTF-8 size fits. Say how many allowed items were left out."""
    order=('activity','recent_commits','uncommitted_files','notes')
    facts=facts|{k:list(facts[k]) for k in order}
    while len(pack(facts).encode())>limit:
        k=next((k for k in order if facts[k]),None)
        if not k:break
        facts[k].pop();facts['omitted_for_size']=facts.get('omitted_for_size',{})|{k:facts.get('omitted_for_size',{}).get(k,0)+1}
    return facts
def review_facts(db,project,root,level='facts',limit=FACT_BYTES):
    """What happened in this project folder, for reviewers: who changed what, open handoffs, recent activity.

    Facts only by default (no verdicts or opinions, so reviewers still judge fresh). Author names and
    emails from Git are never included; a commit is attributed to an AI only via Co-Authored-By trailers.
    Records are checked one by one before any limit applies, so ones that cannot be shared never
    push out ones that can.
    """
    if level not in ('none','facts','full'):raise Refused('memory must be facts, full or none')
    if level=='none':return None
    kinds=FACT_KINDS+(('task','completed','checkpoint')+tuple(SHARED) if level=='full' else ())
    c=scope_settings(db,root)
    def shareable(rel):
        # Same filter as evidence packets: no secret-looking, excluded, ignored-style or linked paths.
        try:return eligible(rel,c) and not scrub(rel)[1] and (root/rel).resolve()==root/rel and not any(separate(x) for x in Path(rel).parents if str(x)!='.')
        except (OSError,ValueError):return False
    known={}
    def separate(folder):
        # A nested repository or independent project inside this folder, checked as it is now.
        if folder not in known:
            p=root/folder;known[folder]=p.is_dir() and (os.path.lexists(p/'.git') or boundary(root,p,c))
        return known[folder]
    readable={}
    def current(rel):
        # The same gate as any evidence read: every path component, Git ignore rules, regular file.
        if rel not in readable:
            try:resolver.read(rel);readable[rel]=True
            except (OSError,UnicodeError,Refused):readable[rel]=False
        return readable[rel]
    when=lambda x:time.strftime('%Y-%m-%d %H:%M',time.localtime(x))
    notes=[]
    from .live_evidence import Resolver
    with Resolver(root,c) as resolver:
     for r in db.execute(f"""SELECT m.kind,m.body,m.author,m.dependencies,m.created,h.target FROM memory_records m LEFT JOIN handoffs h USING(id)
                            WHERE m.project=? AND m.superseded_by IS NULL AND (m.expires IS NULL OR m.expires>?) AND m.verification!='stale'
                            AND m.kind IN ({','.join('?'*len(kinds))}) ORDER BY m.created DESC""",(project,time.time(),*kinds)):
         # All or nothing: the text may describe every file it was saved with, so each one must be shareable.
         files=sorted(json.loads(r['dependencies'] or '{}'))
         if not files or not all(shareable(f) and current(f) for f in files):continue
         item=dict(kind=r['kind'],by=r['author'],note=scrub(r['body'])[0][:300],files=files[:8],when=when(r['created']))
         if r['target']:item['for']=r['target']
         notes.append(item)
         if len(notes)>=12:break
    activity=[dict(ai=r['provider'],event=r['event'].lower(),when=when(r['created']))
              for r in db.execute("""SELECT provider,event,created FROM operation_log WHERE project=? AND event IN ('TASK_STARTED','TASK_COMPLETED','HANDOFF_AVAILABLE')
                                     ORDER BY created DESC LIMIT 8""",(project,))]
    commits=[];uncommitted=[];complete=True
    try:
        if repository(root):
            prefix=git(root,'rev-parse','--show-prefix').strip()      # this folder's place in a larger repository
            # In a larger repository only this folder's file names are ever read: no message and no commit
            # ID, because both can describe or vary with neighbouring folders. --no-renames keeps a file
            # that moved across the boundary from hiding where it came from.
            fields='%x1e%x1f%cs%x1f%x1f%(trailers:key=Co-Authored-By,valueonly,separator=%x2c)' if prefix else '%x1e%h%x1f%cs%x1f%s%x1f%(trailers:key=Co-Authored-By,valueonly,separator=%x2c)'
            skip,size=0,50                  # pages double, so about 200,000 withheld commits cannot hide an allowed one
            for page in range(12):
                raw=git(root,'-c','core.quotepath=off','log',f'--skip={skip}',f'-{size}','--no-merges','--no-renames','--relative','--format='+fields,'--name-only','--','.',ok=(0,128))
                blocks=raw.split('\x1e')[1:]
                for block in blocks:
                    head,_,files=block.partition('\n')
                    h,day,subject,trailers=(head.split('\x1f')+['','','',''])[:4]
                    touched=[f for f in files.split('\n') if f]
                    listed=[f for f in touched if shareable(f)][:8]
                    if not listed:continue
                    # The message may describe every file, so share it only if all of them may be shared.
                    confined=not prefix and all(eligible(f,c,True) for f in touched)
                    ai=sorted({v for k,v in AI_TRAILERS.items() if k in trailers.lower()})
                    commits.append(dict(commit=h or None,day=day,subject=scrub(subject)[0][:120] if confined else None,ai=ai or None,files=listed))
                    if len(commits)>=6:break
                if len(commits)>=6 or len(blocks)<size:break
                skip+=size;size*=2
            else:complete=False
            status=git(root,'status','--porcelain=v1','-z','--untracked-files=normal','--','.')
            entries=iter(status.split('\0'));names=set()
            for x in entries:
                if len(x)<4:continue
                if x[3:].startswith(prefix):names.add(x[3+len(prefix):])
                if x[0] in 'RC' or x[1] in 'RC':next(entries,None)     # the old name follows, without a status prefix
            uncommitted=sorted(n for n in names if shareable(n))[:20]
    except (Refused,subprocess.TimeoutExpired):complete=False
    facts=dict(memory=level,notes=notes,activity=activity,recent_commits=commits,uncommitted_files=uncommitted)
    if not complete:facts['git_history']='incomplete'
    return fit_facts(facts,limit)
def exclusions(db,root):
    # Exclude even an archived child. A move may become visible before the child's next open.
    paths=[Path(r[0]) for r in independent(db)]
    paths=[on_disk(x) if x.is_dir() and not x.is_symlink() else x for x in paths]      # older rows may be spelled differently
    return sorted({str(x.relative_to(root)) for x in paths if x!=root and x.is_relative_to(root)})
def independent(db):
    return db.execute("SELECT p.path,p.fingerprint FROM projects p LEFT JOIN worktrees w ON w.project=p.id WHERE COALESCE(w.kind,'')!='folder'").fetchall()

def scope_settings(db,root):
    return config()|dict(boundaries=exclusions(db,root),registered={r[1] for r in independent(db)})

def permitted(db,root,path,image=False):
    from .live_evidence import Resolver,MEDIA
    if (Path(path).suffix.lower() in MEDIA)!=image:raise Refused('unexpected evidence type')
    with Resolver(root,scope_settings(db,root)) as r:return r.read(path)[0]

def observe(db,b,path,sha,tiles=''):
    k=b['project']
    before=db.execute('SELECT sha FROM file_snapshots WHERE project=? AND path=?',(k,path)).fetchone()
    if before and before[0]!=sha:event(db,b,'FILE_CHANGED')
    db.execute('INSERT OR REPLACE INTO file_snapshots VALUES(?,?,?,?,?)',(k,path,sha,tiles,time.time()))
    kind='image' if tiles else 'source'
    db.execute('INSERT OR IGNORE INTO evidence VALUES(?,?,?,?)',(uid(),k,sha,kind))
    return db.execute('SELECT id FROM evidence WHERE project=? AND sha=? AND kind=?',(k,sha,kind)).fetchone()[0]

def sources(db,root,b,paths):
    if len(paths)>20:raise Refused('narrow the dependency list')
    hashes={};refs=[]
    for path in sorted(set(paths)):
        text=permitted(db,root,path)
        if isinstance(text,bytes):text=text.decode()
        if scrub(text)[1]:raise Refused('sensitive dependency')
        hashes[path]=digest(text)
        refs.append(observe(db,b,path,hashes[path]))
    return hashes,refs

def unchanged(db,root,dependencies):
    from .live_evidence import Resolver
    with Resolver(root,scope_settings(db,root)) as r:
        for path,sha in dependencies.items():
            try:
                if digest(r.read(path)[0])!=sha:return False
            except (OSError,UnicodeError,Refused):return False
    return True

def checkpoint_project(db,root,b,note,kind='checkpoint',paths=(),target='',supersedes='',verified=False):
    validate(db,root,b)
    body=safe(note)
    if kind not in CATEGORIES or target and (kind!='handoff' or target not in PROVIDERS or target==b['provider']):
        raise Refused('unknown category or handoff target')
    if kind=='handoff' and not target:raise Refused('choose the receiving provider')
    deps,refs=sources(db,root,b,paths)
    if verified and not refs:raise Refused('verification requires current evidence')
    k=b['project'];sid=b['stream'];now=time.time();i=uid()
    state='attested with matching files' if verified else 'reported'
    if supersedes and db.execute('UPDATE memory_records SET superseded_by=? WHERE project=? AND stream=? AND id=? AND superseded_by IS NULL',
                              (i,k,sid,supersedes)).rowcount!=1:raise Refused('conflicting or out-of-scope update')
    expires=now+86400*config()['retention_days']
    db.execute('INSERT INTO memory_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
        (i,k,sid,kind,body,b['provider'],now,b['request'],state,pack(refs),pack(deps),None,expires))
    db.execute('INSERT INTO knowledge VALUES(?,?,?)',(i,k,body))
    if kind=='handoff':db.execute('INSERT INTO handoffs VALUES(?,?,?,?,?,?)',(i,k,sid,b['provider'],target,now))
    if kind=='task':db.execute('INSERT INTO tasks VALUES(?,?,?,?,?)',(i,k,sid,'active',now))
    if kind=='completed':db.execute("UPDATE tasks SET state='complete',updated=? WHERE project=? AND stream=? AND state='active'",(now,k,sid))
    event(db,b,dict(handoff='HANDOFF_AVAILABLE',decision='DECISION_RECORDED',task='TASK_STARTED',completed='TASK_COMPLETED',
                    defect='DEFECT_VERIFIED' if verified else 'DEFECT_REPORTED').get(kind,'CHECKPOINT_CREATED'))
    return i

def retrieve(db,root,b,query='',recipient='',limit=8):
    validate(db,root,b)
    terms=list(dict.fromkeys(re.findall(r'\w{3,40}',query)))[:12]
    project=b['project']
    matches=set()
    if terms:
        expression=' OR '.join('"'+t+'"' for t in terms)
        matches={r[0] for r in db.execute('SELECT id FROM knowledge WHERE project=? AND knowledge MATCH ?',(project,expression))}
    rows=db.execute("""SELECT m.*,h.target,t.state FROM memory_records m LEFT JOIN handoffs h USING(id)
        LEFT JOIN tasks t USING(id) WHERE m.project=? AND m.expires>? AND m.superseded_by IS NULL AND m.verification!='stale'
        ORDER BY m.created DESC""",(project,time.time())).fetchall()
    ranking=lambda r:(r['kind']=='instruction',r['target']==(recipient or b['provider']),r['id'] in matches,r['state']=='active',r['created'])
    result=[]
    for r in sorted(rows,key=ranking,reverse=True):
        if r['stream']!=b['stream'] and r['kind'] not in SHARED:continue
        if r['target'] and r['target']!=(recipient or b['provider']):continue
        if r['state']=='complete':continue
        if recipient and r['kind'] in ('history','rejected') and r['id'] not in matches:continue
        deps=json.loads(r['dependencies'])
        if not unchanged(db,root,deps):
            db.execute("UPDATE memory_records SET verification='stale' WHERE id=?",(r['id'],))
            event(db,b,'FILE_CHANGED')
            continue
        result.append(dict(id=r['id'],kind=r['kind'],author=r['author'],note=r['body'],verification=r['verification'],
                           evidence=json.loads(r['refs']),dependencies=deps))
        if len(result)>=limit:break
    return result

def finish_review(db,j,phase):
    b=j['binding'];m=j.get('manifest',{})
    db.execute('INSERT OR REPLACE INTO review_results VALUES(?,?,?,?,?,?)',
               (j['job'],b['project'],b['stream'],phase,m.get('snapshot'),time.time()))
    for call in j['calls']:
        db.execute('INSERT INTO usage_events VALUES(?,?,?,?,?,?)',(uid(),b['project'],j['job'],call['provider'],
                   pack({k:call.get(k) for k in ('usage','status','actual_model','effective_effort','accounting')}),time.time()))
    if phase=='complete':
        for check in j.get('decisions',[])[:5]:
            if not isinstance(check,dict) or check.get('method')!='static literal comparison only':continue
            deps={k:m['files'][k]['sha256'] for k in (check['source'],check['test'])}
            if not all(deps.values()):continue
            body='Static assertion mismatch at '+check['source']+' line '+str(check['line'])+' against '+check['test']+' line '+str(check['assertion'])
            if scrub(body)[1] or db.execute('SELECT 1 FROM memory_records WHERE project=? AND body=? AND dependencies=? AND superseded_by IS NULL AND verification=?',(b['project'],body,pack(deps),'static literal comparison')).fetchone():continue
            refs=[observe(db,b,path,sha) for path,sha in deps.items()]
            key=uid()
            db.execute('INSERT INTO memory_records VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (key,b['project'],b['stream'],'defect',body,b['provider'],time.time(),j['job'],'static literal comparison',pack(refs),pack(deps),None,time.time()+86400*config()['retention_days']))
            db.execute('INSERT INTO knowledge VALUES(?,?,?)',(key,b['project'],body))
            event(db,b,'DEFECT_VERIFIED')
    event(db,b,'TASK_COMPLETED' if phase=='complete' else 'REVIEW_'+phase.upper())

def status(db,root,b,query=''):
    records=retrieve(db,root,b,query)
    sessions={}
    for p in PROVIDERS:
        g=generation(db,b['stream'],p)
        if g['owner'] and g['lease']<=time.time():g['kind']='interrupted'
        sessions[p]=dict(conversation=g['conversation'],generation=g['id'],kind=g['kind'],native=g['native'],busy=g['lease']>time.time())
    reviews=[dict(r) for r in db.execute('SELECT id,state,snapshot FROM review_results WHERE project=? AND stream=? ORDER BY created DESC LIMIT 3',
                                         (b['project'],b['stream']))]
    recent=[dict(r) for r in db.execute("SELECT provider,request,event,created FROM operation_log WHERE project=? AND stream=? AND event IN ('SESSION_UNAVAILABLE','TASK_COMPLETED','TASK_STARTED','FILE_CHANGED') ORDER BY created DESC LIMIT 5",(b['project'],b['stream']))]
    receipts=[]
    for row in db.execute("SELECT u.request,u.receipt FROM usage_events u JOIN turn_requests t ON u.project=t.project AND t.request=u.request JOIN session_generations g ON t.generation=g.id JOIN conversations c ON g.conversation=c.id WHERE u.project=? AND c.stream=? ORDER BY u.created DESC LIMIT 3",(b['project'],b['stream'])):
        meta=json.loads(row['receipt'])
        receipts.append(dict(request=row['request'],**{k:meta.get(k) for k in ('provider','status','error','dispatched_model','dispatched_effort','seconds')}))
    return dict(binding=b,conversations=sessions,memory=records,reviews=reviews,recent=recent,working_turns=receipts,
                streams=[dict(r) for r in db.execute('SELECT id,label,parent FROM workstreams WHERE project=?',(b['project'],))],
                inference_calls=0,host_chat='external, unchanged. Use a clean host chat when changing projects.')

def forget_task(db,b):
    sid=b['stream'];k=b['project']
    idle(db,k)
    # One stream is the deletion boundary. Never guess between several active objectives.
    if db.execute("SELECT COUNT(*) FROM tasks t JOIN memory_records m USING(id) WHERE t.stream=? AND t.state='active' AND m.superseded_by IS NULL AND m.expires>?",(sid,time.time())).fetchone()[0]>1:
        raise Refused('multiple active tasks, complete or supersede the conflicting objectives first')
    # Remove task-scoped records, dependent histories and generated review artifacts.
    ids=[r[0] for r in db.execute('SELECT id FROM memory_records WHERE stream=? AND kind NOT IN ('+','.join('?' for _ in SHARED)+')',(sid,*SHARED))]
    for i in ids:
        for table in ('knowledge','memory_records','handoffs','tasks'):db.execute('DELETE FROM '+table+' WHERE id=?',(i,))
    db.execute('DELETE FROM jobs WHERE id IN (SELECT id FROM review_results WHERE project=? AND stream=?)',(k,sid))
    db.execute('DELETE FROM review_results WHERE project=? AND stream=?',(k,sid))
    old=[]
    for p in PROVIDERS:
        g=generation(db,sid,p)
        old.extend(r[0] for r in db.execute('SELECT id FROM session_generations WHERE conversation=?',(g['conversation'],)))
        rollover(db,g,'forgotten')
        db.execute('DELETE FROM session_generations WHERE conversation=? AND active=0',(g['conversation'],))
    b['generation']=generation(db,sid,b['provider'])['id']
    event(db,b,'TASK_FORGOTTEN')
    return old

def intent(task):
    text=task.strip().lower().rstrip('.?!')
    if re.fullmatch(r'(?:create|open) (?:a )?(?:new )?project',text):return 'open'
    if re.fullmatch(r'(?:continue|resume|reopen) (?:this |the |yesterday.s )?project',text):return 'recover'
    if re.match(r'^(start|create) (a )?(separate|independent|new) (workstream|chat|task|deliverable|objective)\b',text):return 'separate'
    if re.match(r'^start fresh\b',text):return 'fresh'
    if re.match(r'^continue what (codex|claude|antigravity) was doing$',text):return 'continue'
    if re.fullmatch(r'(?:continue|pick up|take over) (?:the |my )?(?:peerless )?handoff(?: from (?:codex|claude|antigravity))?',text):return 'recover'
    return {'return to the previous task':'previous','forget this task':'forget-task','close this project':'archive',
            'duplicate this project without its history':'duplicate','project status':'status','what is the project status':'status'}.get(text)

APP_NAMES={'codex':'Codex','claude':'Claude Code','antigravity':'Antigravity'}
def compact(result):
    """Short view of a lifecycle result for a host AI: notes, handoffs, latest reviews and stream IDs.

    The full result (bindings, conversations, receipts) stays available with detail=true.
    """
    if not isinstance(result,dict) or 'binding' not in result:return result
    b=result['binding']
    def note(m):
        out=dict(id=m['id'],kind=m['kind'],author=m.get('author'),note=m.get('note'),verification=m.get('verification'),
                 files={k:v[:12] for k,v in (m.get('dependencies') or {}).items()})
        if m.get('target'):out['for']=m['target']
        return out
    memory=[note(m) for m in result.get('memory') or []]
    out=dict(project=b.get('project'),stream=b.get('stream'),
             handoffs=[m for m in memory if m['kind']=='handoff'],notes=[m for m in memory if m['kind']!='handoff'],
             reviews=[dict(job=r.get('id'),state=r.get('state')) for r in (result.get('reviews') or [])[:3]],
             streams=[dict(id=s['id'],label=s['label']) for s in result.get('streams') or []],
             inference_calls=result.get('inference_calls',0))
    for k in ('record','next','forgotten','local_cleanup_pending'):
        if k in result:out[k]=result[k]
    out['detail']='Pass detail=true for bindings, conversations and receipts.'
    return out

ACTIONS='open nested status recover archive fresh separate previous resume continue checkpoint handoff visual forget forget-task duplicate turn'.split()
def operate(store,root,p,action='status',*,task='',kind='checkpoint',stream='',provider='',paths=(),verified=False,
            supersedes='',request='',connection='',destination='',mode='auto',budget=16000,adapter=None):
    if action=='auto':action=intent(task)
    if action not in ACTIONS:raise Refused('unknown lifecycle action')
    if request and not re.fullmatch(r'[A-Za-z0-9-]{1,100}',request):raise Refused('invalid request ID')
    if action=='turn':
        from . import sessions
        return sessions.work(store,root,p,provider,task,stream,connection,request,mode,budget,paths,adapter)
    if action=='duplicate':
        if not destination:raise Refused('select the independently copied destination folder')
        if mark(root_of(destination))[0]==mark(root_of(root))[0]:raise Refused('select an independent copy')
        root=destination
    purge=[]
    with store.db() as db:
        if action=='duplicate' and resolve_project(db,root,True)[1]:raise Refused('destination already has history')
        path,b=open_project(db,root,p,connection,nested=action in ('nested','duplicate'),stream=stream,request=request,
            reopen=action in ('recover','open'),create=action not in ('forget','forget-task','archive','previous','resume'))
        k=b['project']
        if action in ('separate','previous','continue'):
            if action=='previous':
                row=db.execute('SELECT previous FROM host_connections WHERE id=?',(b['host'],)).fetchone()
                if not row[0]:raise Refused('no previous task on this host')
                sid=row[0]
            elif action=='continue':
                source=provider or next((v for v in PROVIDERS if v in task.lower()),None)
                row=db.execute("""SELECT DISTINCT stream FROM memory_records WHERE project=? AND author=? AND expires>? AND superseded_by IS NULL
                    AND verification!='stale' AND kind IN ('task','handoff','checkpoint')""",(k,source,time.time())).fetchall()
                if not row:
                    row=db.execute('''SELECT DISTINCT c.stream FROM conversations c JOIN session_generations g ON g.conversation=c.id
                                     WHERE c.project=? AND c.provider=? AND g.active=1 AND g.native IS NOT NULL''',(k,source)).fetchall()
                if len(row)!=1:raise Refused('no unambiguous workstream from this author, choose one in status')
                sid=row[0][0]
            else:sid=create_workstream(db,k,task[:100] or 'separate task',b['stream'])
            path,b=open_project(db,path,p,connection,stream=sid,request=b['request'])
            if action=='separate':checkpoint_project(db,path,b,task or 'separate task','task')
        if action=='fresh':
            idle(db,k)
            for peer in PROVIDERS:
                rollover(db,generation(db,b['stream'],peer))
            b['generation']=generation(db,b['stream'],p)['id']
            event(db,b,'SESSION_CREATED')
        if action=='archive':
            archive_project(db,b)
            return dict(project=k,archived=True)
        if action=='visual':
            from . import visual
            if len(paths)!=1:raise Refused('specify one reviewed image')
            permitted(db,path,paths[0],True)
            return visual.compare(db,path,b,paths[0])
        if action=='forget':
            purge=forget_project(db,b);result=dict(project=k,forgotten=True)
            from .learning import forget_lessons
            forget_lessons(store.state,b['project'])
            from .builds import purge as purge_builds
            purge_builds(store,b['project'])
        else:
            if action=='forget-task':purge=forget_task(db,b)
            record=None
            if action in ('checkpoint','handoff'):
                record=checkpoint_project(db,path,b,task,'handoff' if action=='handoff' else kind,paths,provider,supersedes,verified)
            result=status(db,path,b,task)|dict(record=record)
            if action=='handoff' and record:
                app=APP_NAMES.get(provider,provider)
                result['next']=f'Open this same folder in {app} and say: "Continue the Peerless handoff from {b["provider"]}."'
    if purge:
        from . import sessions
        result['local_cleanup_pending']=sessions.purge(store.state,purge)
    return result

def hook(store,p,event_name,payload):
    if p not in PROVIDERS or event_name not in ('SessionStart','Stop'):raise Refused('unknown event')
    if os.environ.get('PEERLESS_CHILD'):return
    # Consume exactly the event's workspace and connection. Discard transcripts, model output and prompts.
    sid=payload.get('conversationId' if p=='antigravity' else 'session_id')
    if not sid or not isinstance(sid,str) or payload.get('rootConversationId') not in ('',None,sid) or payload.get('agent_id'):return
    if (payload.get('hookEventName') or payload.get('hook_event_name') or event_name)!=event_name:return
    paths=payload.get('workspacePaths') or [payload.get('cwd')]
    if len(paths)!=1 or not paths[0]:return
    root=root_of(paths[0])
    with store.db() as db:
        path,b=open_project(db,root,p,'hook:'+digest(sid),create=event_name=='SessionStart',reopen=event_name=='SessionStart')
        if event_name=='Stop':
            # A completion notification is not evidence that a decision is correct.
            event(db,b,'HOST_STOPPED')
        return b['project']

def cleanup(store):
    # Delete only expired, bridge-created stores. Keep bindings and usage to prevent ID reuse.
    with store.db() as db:
        ids=[r[0] for r in db.execute('SELECT id FROM session_generations WHERE active=0 AND native IS NOT NULL AND updated<?',(time.time()-86400*config()['retention_days'],))]
    if ids:
        from . import sessions
        if not sessions.purge(store.state,ids):
            with store.db() as db:db.executemany('UPDATE session_generations SET native=NULL WHERE active=0 AND id=?',[(v,) for v in ids])

def diagnostics(store):
    with store.db() as db:
        return dict(database=db.execute('PRAGMA quick_check(1)').fetchone()[0],
                    projects=db.execute('SELECT count(*) FROM projects WHERE archived=0').fetchone()[0],
                    interrupted=db.execute("SELECT count(*) FROM session_generations WHERE active=1 AND (kind='uncertain' OR (owner IS NOT NULL AND lease<?))",(time.time(),)).fetchone()[0],
                    bindings=db.execute('SELECT count(*) FROM session_generations WHERE active=1').fetchone()[0],
                    hook_hosts={p:db.execute("SELECT count(DISTINCT host) FROM operation_log WHERE provider=? AND event='HOST_STOPPED'",(p,)).fetchone()[0] for p in PROVIDERS})

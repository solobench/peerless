"""Bounded, read-only inventory. Never execute filters or project code."""
import functools
import ast, difflib, fnmatch, hashlib, json, os, re, stat, subprocess, tempfile, time
from pathlib import Path as P
from collections import Counter

HOME=P.home().resolve()
# PEERLESS_HOME holds the install (runtime, releases, config); PEERLESS_STATE the private job store.
BASE=P(os.environ.get('PEERLESS_HOME') or HOME/'.peerless')
STATE=P(os.environ.get('PEERLESS_STATE') or HOME/'Library/Application Support/Peerless')
PKG=P(__file__).resolve().parent
DATA=PKG/'data'
def location_env():
    """Pass custom install, state and CLI locations on to child bridge processes."""
    names=('PEERLESS_HOME','PEERLESS_STATE','PEERLESS_BIN_DIR','PEERLESS_CODEX_BIN','PEERLESS_CLAUDE_BIN','PEERLESS_AGY_BIN')
    return {k:os.environ[k] for k in names if os.environ.get(k)}
def self_command(*args):
    """Command line that re-runs this exact package copy in isolated mode."""
    import sys
    boot=f'import sys;sys.path.insert(0,{str(PKG.parent)!r});from peerless.cli import run_cli;run_cli()'
    return [sys.executable,'-I','-c',boot,*args]
PROVIDERS=('codex','claude','antigravity')
MODEL_ID=re.compile(r'[A-Za-z0-9][\w.-]{0,69}')
def model_table():
    """Model tiers: data/models.json, with per-key overrides from <install>/models.json."""
    base=json.loads((P(__file__).parent/'data'/'models.json').read_text())
    user=BASE/'models.json'
    if user.is_file():
        extra=json.loads(user.read_text())
        if not isinstance(extra,dict) or set(extra)-set(base):raise Refused('models.json: unknown section')
        for k,v in extra.items():
            if k.startswith('_'):continue
            if not isinstance(v,dict) or set(v)-set(base[k]):raise Refused('models.json: unknown key in '+k)
            base[k]=base[k]|v
    for k,v in base.items():
        if k.startswith('_'):continue
        if not all(isinstance(x,str) and MODEL_ID.fullmatch(x) for x in v.values()):raise Refused('models.json: invalid model name in '+k)
    return base
DEFAULT=dict(parallel=2,call_seconds=180,job_seconds=720,calls=10,context_tokens=16000,
             reply_tokens=1500,retention_days=30,exclude=[],disabled=[],quant_roots=[],bin_dir='',
             models=None)
def config(f=None,*,migrate=False):
    f=f or BASE/'config.json'
    # Model IDs come from the tier table (models.json); config.json keeps a compatibility copy.
    defaults=DEFAULT|dict(models=dict(model_table()['config_defaults']))
    c=defaults | (json.loads(f.read_text()) if f.exists() else {})
    if set(c)!=set(defaults):raise Refused('config.json: unknown setting '+', '.join(sorted(set(c)-set(defaults))))
    for k,v in defaults.items():
        if type(c[k])!=type(v) or (type(v)==int and not 1<=c[k]<=(365 if k=='retention_days' else v)):
            raise ValueError("invalid config limit")
    if c['context_tokens']<4000 or c['reply_tokens']<100 or set(c['models'])!=set(PROVIDERS):raise Refused('invalid model or context limits')
    if not all(isinstance(v,str) and re.fullmatch(r'[\w.-]{0,70}',v) for v in c['models'].values()):
        raise ValueError("invalid model id")
    c['models']=dict(defaults['models'])
    c['efforts']={p:'high' for p in PROVIDERS}
    if f==BASE/'config.json' and (w:=preferences()['wait']):
        c['call_seconds']=w=max(30,min(900,w));c['job_seconds']=max(c['job_seconds'],min(3600,4*w))
    return c

PREFERENCES=dict(reviewers=[],author='',keep_history=True,wait=0,look={},test_read=[])          # wait: seconds for one answer, 0 for the limit in config.json
def preferences(**change):
    """Choices that older versions do not know. Kept apart so that config.json still works after a rollback."""
    f=BASE/'preferences.json'
    try:old=json.loads(f.read_text())
    except FileNotFoundError:old={}
    except ValueError:raise Refused('preferences.json is damaged, delete it to use the defaults')
    out={k:old[k] if type(old.get(k))==type(v) else v for k,v in PREFERENCES.items()}
    out['reviewers']=[p for p in out['reviewers'] if p in PROVIDERS]
    if change:
        out|=change;BASE.mkdir(parents=True,exist_ok=True,mode=0o700);t=f.with_suffix('.new');t.write_text(json.dumps(old|out,indent=1));t.replace(f)
    return out
def digest(s):
    return hashlib.sha256(s if isinstance(s,bytes) else s.encode()).hexdigest()
def pack(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'),sort_keys=True)
def material(x):
    """The same, for text that goes between the tags of a prompt. Project text that looks like one of those tags stays readable, but cannot end the block."""
    return re.sub(r'<(?=(?:[\s/\u200b-\u200f\u2060\ufeff]|\\[nrt])*(?:%s)\b)'%TAGS,r'\\u003c',pack(x),flags=re.I)
TAGS='project_material|conversation|other_answers|question|round_context|round|boundaries|earlier_attempt|request|task|nonce|rules|reply_format|reply_contract|examples?|severity|role|kinds|output'
class Refused(Exception): pass
def on_disk(path):
    """The path as the filesystem stores it, so APP, app and differently composed accents are one folder."""
    import fcntl
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try:return P(os.fsdecode(fcntl.fcntl(fd,fcntl.F_GETPATH,b'\0'*1024).split(b'\0',1)[0]))
    finally:os.close(fd)
def root_of(path):
    p=P(path)
    if p.is_absolute() and not p.is_dir():raise Refused(f'there is no folder {p.name}')
    if not p.is_absolute() or '..' in p.parts or p.resolve(strict=True)!=p or not p.is_dir():
        raise Refused("provide one canonical absolute folder, without links or traversal")
    p=on_disk(p)
    if p==HOME or p in HOME.parents or p in [HOME/k for k in ('Desktop','Downloads','Documents','Developer','Projects')] or len(p.parts)<4:
        raise Refused("select a specific project")
    if any(p.is_relative_to(k) for k in [BASE,HOME/'Library',P('/System'),P('/Library'),P('/usr'),P('/etc'),P('/private/etc')]) or any(k.startswith('.') for k in p.parts[1:]):
        raise Refused("protected folder")
    return p
def identity(root):
    st=root.stat()
    return digest(f'{root}:{st.st_dev}:{st.st_ino}')[:24]

BADNAME=re.compile(r'(?i)(?:^\.|(?:^|[._ -])(?:env|api[-_]?key|secret[s]?|passwords?|creds?|credentials?|cookies?|tokens?|vault|private|id_rsa|ssh|session[s]?|finance|financials?|ledger[s]?|payroll|positions?|trades?|statements?|orders?[-_]?history|accounts?|brokers?|personal|customer[s]?|contacts?|secrets?[-_]?manager|auth|passwd|keys?|canary|wallet|backup|dump|generated|vendor|dist|build|coverage|out|target|node_modules|venv|__pycache__|cache|logs?|data|datasets?|archive|third_party|dependencies|deriveddata|pods|lock|bundle|min)(?:[._ -]|$)|[\x00-\x1f\\]|\.map$)')
EXT=set('py pyw js jsx ts tsx cjs mjs html css scss rb go rs c h cc cs cpp hpp kt java swift scala sh zsh bash fish sql r php lua pl vue svelte md mdx txt rst tex toml yaml yml json xml graphql proto dart ex exs clj fs erl zig gradle'.split())
SENSITIVE=re.compile(r'''(?ix)
(?:\b(?:key|api[ _-]?key|access[ _-]?key|auth(?:orization)?|password|passphrase|passwd|secret|client[_-]?secret|token|cookie|bearer|private[_-]?key|canary|credential|ssn|account[_-]?(?:id|number)|pan[_-]?number|routing[_-]?number)\b["']?\s*(?:[:=]|\s+\S))
|(?:[a-z0-9_-]*(?:secret|canary|token|password|api_key|credential|private_key)[a-z0-9_-]*\s*["']?\s*[:=])
|(?:(?:^|[^a-z])(?:pass|pwd|passcode)["']?\s*(?:=>|[:=])\s*["'][^"'\s$]{4,}["'])          # DB_PASS = "..."
|(?-i:(?:^|[\s;])(?:[A-Z0-9_]*_(?:PASS|PWD|PASSCODE)\s*[:=]|(?:PASS|PWD|PASSCODE)=)\s*(?!["']?[$(]|\d{1,3}\b|(?:true|false|True|False|None)\b)\S)          # DB_PASS=...
|(?:\b\w+_(?:pass|pwd|passcode)=(?=\S*\d)[^\s("'$]{4,}(?:\s|$)|^[\s-]*(?:\w+_)?(?:pass|pwd|passcode):\s+(?=\S*\d)[^\s("'$]{4,}\s*$)          # db_pass=..., pass: ...
|(?:(?:encryption|signing|account|shared|master|storage)_?key["']?\s*(?:=>|[:=])\s*["']?[^\s"'$(]{6,}|(?:secret|password|token)\s+["'][^"'\s$]{6,}["'])
|(?:\s-u\s*["']?(?!\d+:\d+)[\w.@-]+:[^\s"'$]{4,}|\bmysql\w*\s(?:.*\s)?-p["']?[^\s$"'-]{4,})          # on a command line
|(?:\bglsa_|\bsntry[su]_|\blin_api_|\bfigd_|\bdckr_pat_|\bATATT3x|\bPMAK-|\bsq0(?:atp|csp)-|AGE-SECRET-KEY-)
|(?:\b(?:sk|rk)_(?:live|test)_|\bwhsec_|\bnpm_(?=[a-z]*\d)[a-z0-9]{8,}|\bhf_(?=[a-z]*\d)[a-z0-9]{8,}|\bSG\.[\w-]{8,}|\bpypi-[\w-]{8,}|\bshp(?:at|ss|ca)_|\bya29\.|\bxapp-|\bnvapi-|\bgsk_[a-z0-9]{8,}|\bdop_v1_)
|(?:\bsk-[a-z0-9_-]{3,}|gh[pousr]_|github_pat_|xox[baprs]-|AKIA|ASIA|AIza|eyJ|glpat-|-----BEGIN|ssh-rsa|ssh-ed25519|CANARY[-_]|dummy[-_]secret)
|(?:[\w.+-]+@[\w.-]+\.[A-Za-z]{2,})|(?:\b\d[ -]?){10,18}\b|(?:[a-z0-9]+://[^/\s]+[@:])|(?:/Users/|/home/|\\Users\\)
|(?:[a-zA-Z0-9_+/=-]{32,})|(?:\b(?:balance|pnl|equity|net_worth|address|mobile|phone|iban|dob|birthdate)\s*[:=]\s*[-$\d])''')
@functools.lru_cache(maxsize=65536)
def unsafe_component(x):
    return (not x or x in ('.','..') or not x.isprintable() or '\\' in x or ':' in x or
            bool(SENSITIVE.search(x)) or any(ch in x for ch in '\u200b\u200c\u200d\u200e\u200f'))

# Do not treat the concatenation of ordinary path components as a base64 secret.
# No relaxation for isolated credentials, URLs, opaque strings, or absolute paths.
_REL=re.compile(r"(?<![\w+./=\\-])(?:[\w.-]+/)+[\w.-]+(?:/)?(?![\w+/=.-])")
def path_mask(line):
    def replace(m):
        value=m[0].rstrip('/')
        if not P(value).suffix and not m[0].endswith('/'):return m[0]
        if not all(not unsafe_component(x) and not x.startswith('.') for x in value.split('/')):return m[0]
        return 'relative.file'
    line=_REL.sub(replace,line)
    # A loop variable or membership test is not an assignment of a key.
    line=re.sub(r'\b(for|if|elif|and|or)\s+key\s+(?=(?:not\s+)?in\s)',r'\1 field ',line)
    line=re.sub(r'\bkey\s*=\s*(?=lambda\s+\w+\s*:)', 'sort_by=',line)
    # Exclude arithmetic, comment rules and descriptive lowercase identifiers from
    # the opaque-token heuristic. Assignment rules and known token prefixes still apply.
    line=re.sub(r'(?<![\w+])(?:[0-9]{1,4}\+){6,}[0-9]{1,4}(?![\w+])','sum',line)
    line=re.sub(r'(?<!\S)([-=_+/])\1{31,}(?!\S)','rule',line)
    return re.sub(r'(?<![\w-])[a-z]{3,16}(?:_[a-z]{3,16}){3,}(?![\w-])',lambda m: m[0] if re.search('key|password|token|canary|secret|auth|credential|private',m[0]) else 'identifier',line)

def scrub(s):
    if not isinstance(s,str): raise Refused('text required')
    if '-----BEGIN' in s or '\x00' in s or re.search(r'[\u200b-\u200f\u202a-\u202e\u2066-\u2069]',s):
        return '[withheld]',1
    lines=s.split('\n')
    mask=[bool(len(x)>1600 or SENSITIVE.search(path_mask(x))) for x in lines]
    for i,line in enumerate(lines[:-1]):
        if mask[i] and line.rstrip().endswith((':','=','\\')):mask[i+1]=True
    return '\n'.join('[redacted]' if mask[i] else l for i,l in enumerate(lines)),sum(mask)
def clean(s,limit=2000):
    return scrub(s)[0][:limit]
# Never readable, whatever the user allows: files that exist to hold credentials.
HARD=re.compile(r'(?i)^(?:\.env.*|\.netrc|\.npmrc|\.pypirc|\.git|\.ssh|\.aws|\.gnupg|id_(?:rsa|dsa|ecdsa|ed25519).*|.*\.(?:pem|key|p12|pfx|jks|keystore|kdbx)|credentials?(?:\..*)?|secrets?(?:\..*)?|passwords?(?:\..*)?)$')
def allowed_name(rel,c):
    """The user opened this path for review in this folder. Credential files stay closed and lines are still scrubbed."""
    return any(fnmatch.fnmatch(rel,x) or rel==x or rel.startswith(x.rstrip('/')+'/') or x.startswith(rel+'/') for x in c.get('allow',[])) and not any(HARD.match(k) for k in P(rel).parts)
@functools.lru_cache(maxsize=65536)
def private_name(x):return bool(BADNAME.search(x))
def eligible(rel,c,folder=False):
    p=P(rel)
    if p.is_absolute() or '..' in p.parts or rel.startswith(':') or len(rel)>1024 or any(unsafe_component(x) for x in p.parts) and not allowed_name(rel,c) or not rel.isprintable():return False
    if any(p.is_relative_to(child) for child in c.get('boundaries',[])):return False
    if any(fnmatch.fnmatch(rel,x) for x in c['exclude']) or any(private_name(k) for k in p.parts) and not allowed_name(rel,c):return False
    return folder or p.suffix.lower()[1:] in EXT or p.name in ('Dockerfile','Makefile','README','LICENSE') or allowed_name(rel,c)          # the person named this file
def readfile(root,rel):
    # Walk every component with O_NOFOLLOW. No sockets, device files or hardlinked data.
    fd=os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        parts=P(rel).parts
        if not parts or '..' in parts or P(rel).is_absolute():raise Refused('invalid path')
        for part in parts[:-1]:
            nxt=os.open(part,os.O_RDONLY|os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=fd)
            os.close(fd);fd=nxt
        with os.fdopen(os.open(parts[-1],os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            a=os.fstat(f.fileno())
            if not stat.S_ISREG(a.st_mode) or a.st_nlink!=1 or a.st_size>262144:raise Refused('type or size')
            b=f.read(262145)
            if len(b)!=a.st_size or os.fstat(f.fileno()).st_mtime_ns!=a.st_mtime_ns:raise Refused('changed during read')
            if b'\0' in b:raise Refused('binary')
            return b.decode()
    finally:os.close(fd)

@functools.lru_cache(maxsize=256)
def _hook_index(root,given,here):
    ask=lambda what:subprocess.run(['/usr/bin/git','rev-parse',what],cwd=root,env={'PATH':'/usr/bin:/bin','HOME':str(HOME),'GIT_CONFIG_GLOBAL':'/dev/null','GIT_CONFIG_NOSYSTEM':'1'},capture_output=True,text=True).stdout.rstrip('\n')
    folder=ask('--absolute-git-dir')
    for base in (here,ask('--show-toplevel')):
        at=os.path.realpath(os.path.join(base,given))
        if folder and os.path.exists(at) and os.path.realpath(folder) in map(str,P(at).parents):return at
    return ''
def hook_index(root):
    """Inside a hook of `git commit -a` or `git commit FILE`, Git names another index: the one it is about to commit. Only for its own repository."""
    given=os.environ.get('GIT_INDEX_FILE')
    return _hook_index(str(root),given,os.getcwd()) if given else ''
def git_bytes(root,*args,stdin=None,ok=(0,),limit=16_000_000,timeout=60,extra=None):
    env={'PATH':'/usr/bin:/bin','HOME':str(HOME),'GIT_OPTIONAL_LOCKS':'0','GIT_CONFIG_GLOBAL':'/dev/null',
         'GIT_CONFIG_NOSYSTEM':'1','GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1','GIT_NO_REPLACE_OBJECTS':'1',
         'GIT_LITERAL_PATHSPECS':'1','LC_ALL':'C','GIT_PAGER':'cat',**(extra or {})}
    if 'check-ignore' in args:env.pop('GIT_LITERAL_PATHSPECS')
    if hook_index(root):env['GIT_INDEX_FILE']=hook_index(root)
    a=subprocess.run(['/usr/bin/git','-c','core.fsmonitor=false','-c','core.hooksPath=/dev/null','-c','diff.external=','--no-pager',*args],
        cwd=root,env=env,input=stdin,capture_output=True,timeout=timeout)
    if a.returncode not in ok or len(a.stdout)>limit:raise Refused('Git metadata unavailable or oversized')
    return a.stdout
def git(root,*args,stdin=None,ok=(0,)):
    try:return git_bytes(root,*args,stdin=stdin,ok=ok).decode('utf8','strict')
    except UnicodeDecodeError:raise Refused('Git names something here that is not UTF-8 text, probably a file name. Peerless cannot handle that') from None
WHOLE=re.compile(r'(?i)\b(?:whole|entire|full|complete|all (?:of )?the|every)\s+(?:project|repo(?:sitory)?|code ?base|files?)\b|\bproject[- ]wide\b|\baudit\b')
CHANGED=re.compile(r"(?i)\b(?:chang(?:e|es|ed)|diffs?|uncommitted|unstaged|staged|modif(?:ied|ications?)|edit(?:s|ed)|patch|pull request|pr|commits?|(?:just|recently) (?:wrote|added|fixed|updated))\b")
STAGED=re.compile(r"(?i)\b(?:only|just)?\s*(?:what(?:ever)?|the (?:changes|files|patch|diff)|changes|files)?\s*(?:(?:that )?(?:i|we)(?:['’]ve| have)? (?:just )?)?staged\b|\bgit index\b|\bnext commit\b|\babout to commit\b|\bready to commit\b")
NOT_STAGED=re.compile(r"(?i)\b(?:unstaged|not (?:yet )?staged|staged (?:and|or|plus) unstaged|uncommitted)\b")
def auto_scope(root,task):
    """'changes' only when the task is about changes and there are uncommitted ones; otherwise 'project'.

    A question about behaviour can depend on an unchanged file, so narrowing it to the diff would hide
    the answer. Project scope already ranks changed files first, at the same size per call.
    """
    if STAGED.search(task or '') and not NOT_STAGED.search(task or '') and repository(root):return 'staged'
    if not CHANGED.search(re.sub(r'(?i)\b(?:leave|keep)\b[^.]*\bunchanged\b|\b(?:no|without|do not|don.t) (?:\w+ )?(?:edits?|chang\w+)\b','',task or '')):return 'project'
    if WHOLE.search(task or '') or not repository(root):return 'project'
    try:head,_,before,index,extra=gitinfo(root)
    except Refused:return 'project'
    if extra or index!=before:return 'changes'
    try:dirty=git(root,'diff','--name-only','-z','--','.').strip('\0')
    except Refused:return 'project'
    return 'changes' if dirty else 'project'
def repository(root):
    cur=root
    while cur!=HOME and cur!=cur.parent:
        d=cur/'.git'
        if d.is_symlink():raise Refused('linked .git path')
        if d.exists():
            if d.is_file():
                link=d.read_text()[:2048].strip()
                path=P(link.removeprefix('gitdir: '))
                if not path.is_absolute() or path.parent.name!='worktrees' or path.parent.parent.name!='.git' or (path/'gitdir').read_text().strip()!=str(d):
                    raise Refused('unrecognized gitdir')
            return True
        cur=cur.parent
    return False
def gitinfo(root):
    commit=git(root,'rev-parse','--verify','HEAD',ok=(0,128)).strip()
    if git(root,'rev-parse','--show-prefix').strip():
        # A folder inside a larger repository: identify its own content. The repository's commit and
        # branch also change with neighbouring folders and must not influence this one.
        head=git(root,'rev-parse','--verify','-q','HEAD:./',ok=(0,1,128)).strip() if commit else '';branch=''
    else:head=commit;branch=git(root,'symbolic-ref','--short','-q','HEAD',ok=(0,1)).strip()
    def rows(data):
        result={}
        for row in data.rstrip('\0').split('\0') if data else []:
            meta,path=row.split('\t',1)
            mode,oid=meta.split()[0],next(x for x in meta.split() if len(x)>=40)
            if mode.startswith('100'):result[path]=oid
        return result
    index=rows(git(root,'ls-files','-z','--stage','--','.'))
    before=rows(git(root,'ls-tree','-rz','HEAD','--','.')) if commit else {}
    extra=git(root,'ls-files','-z','--others','--exclude-standard','--','.').split('\0')
    return head,clean(branch,120),before,index,set(extra)-{''}
def blob(root,oid):
    if not oid:return ''
    if int(git(root,'cat-file','-s',oid))>262144:raise Refused('oversized historical blob')
    data=git(root,'cat-file','blob',oid)
    if '\0' in data:raise Refused('binary blob')
    return data
def boundary(root,path,c):
    # A previously independent non-Git folder can be moved inside another project.
    # Check only directories encountered during an explicitly requested inventory.
    if not c.get('registered') or root==path:return False
    from .lifecycle import mark
    try:return mark(path)[0] in c['registered']
    except (Refused,OSError):return True

def nongit(root,c,count):
    names=set()
    with tempfile.TemporaryDirectory() as t:
        # A private empty index lets Git evaluate nested .gitignore files without init in the project.
        git(P(t),'init','-q','--bare')
        for cur,dirs,files in os.walk(root,followlinks=False):
            p=P(cur)
            if p!=root and ((p/'.git').exists() or boundary(root,p,c)):
                dirs.clear();count['nested']+=1;continue
            items={str((p/k).relative_to(root)):k for k in dirs+files}
            valid={x for x,k in items.items() if eligible(x,c,k in dirs) and not (p/k).is_symlink()}
            if valid and any(os.path.lexists(k/'.gitignore') for k in (p,*[a for a in p.parents if a.is_relative_to(root)])):
                ignored=set(git(root,'--git-dir='+t,'--work-tree='+str(root),'check-ignore','--no-index','-z','--stdin',
                             stdin=('\0'.join(valid)+'\0').encode(),ok=(0,1)).split('\0'))
                valid-=ignored
            count['excluded']+=len(items)-len(valid)
            dirs[:]=sorted(k for x,k in items.items() if x in valid and k in dirs)
            names.update(x for x,k in items.items() if x in valid and k in files)
            if len(names)>2000:count['inventory_limit']+=1;break
    return names

SHORTENED='(diff shortened: '
def diff_parts(title,old,new,room=4800):
    """A diff in pieces that fit. Added lines are sent as numbered lines anyway, so only removed lines have to follow in full."""
    rows=list(difflib.unified_diff(old.splitlines(),new.splitlines(),lineterm='',n=2));head=[];used=len(title)
    while rows and used+len(rows[0])+1<=room:used+=len(rows[0])+1;head.append(rows.pop(0))
    if not rows:return ['\n'.join([title,*head])]
    at=next((l for l in reversed(head) if l.startswith('@@')),'');rest=[]
    for l in rows:
        if l.startswith('@@'):at=l
        elif l.startswith('-'):rest+=[at,l] if at else [l];at=''
    parts=['\n'.join([title,*head,SHORTENED+'added lines are in the numbered lines'+(', removed lines follow)' if rest else ')')])]
    follow=title+' (continued, removed lines only)';piece=[follow];used=len(follow)
    for l in rest:
        if used+len(l)+1>room and len(piece)>1:parts.append('\n'.join(piece));piece=[follow];used=len(follow)
        piece.append(l);used+=len(l)+1
    return parts+(['\n'.join(piece)] if len(piece)>1 else [])

def removed_lines(changes):
    """The removed lines in such a diff, without its two header lines."""
    rows=changes.split('\n')
    return [l[1:] for i,l in enumerate(rows) if l.startswith('-') and not (l=='--- ' and i and rows[i-1] in ('staged','unstaged'))]

def snapshot(root,task,scope,c,batch=0,previous=None,requested=None,refresh=None):
    counts=Counter(); isgit=repository(root)
    head,branch,base,idx,extra=gitinfo(root) if isgit else ('','',{}, {},nongit(root,c,counts))
    paths=sorted(set(base)|set(idx)|extra,key=lambda x:(x not in extra and base.get(x)==idx.get(x),x))
    entries={};texts={};patches={};removed={};scores={};total=redactions=0;symbols=set()
    terms=set(re.findall(r'[\w.]{4,}',task.casefold()))
    edges={};stamps={};reused=0
    for rel in paths:
        if len(entries)>=2000 or total>=12_000_000:counts['inventory_limit']+=1;break
        if not eligible(rel,c):counts['excluded']+=1;continue
        b,i=base.get(rel),idx.get(rel)
        try:
            for parent in P(rel).parents:
                if str(parent)=='.':continue
                if parent not in edges:edges[parent]=(root/parent/'.git').exists() or boundary(root,root/parent,c)
                if edges[parent]:raise Refused('nested')
            try:
                st=(root/rel).lstat()
                stamp=[st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]
                prior=(refresh or {}).get('files',{}).get(rel)
                if (refresh and prior and rel not in refresh['ranges'] and prior.get('base')==b and prior.get('index')==i
                    and refresh.get('stamps',{}).get(rel)==stamp and stat.S_ISREG(st.st_mode) and st.st_nlink==1):
                    entries[rel]=prior;stamps[rel]=stamp;reused+=1;total+=st.st_size;continue
                raw=readfile(root,rel);stamps[rel]=stamp
            except FileNotFoundError:
                if not (b or i):raise
                raw=None
            source=raw or ''
            workhash=hashlib.new('sha1' if len(i or '')==40 else 'sha256',b'blob '+str(len(source.encode())).encode()+b'\0'+source.encode()).hexdigest() if raw is not None else None
            labels=[]
            if b!=i:labels.append('staged')
            if rel in extra:labels.append('untracked' if isgit else 'file')
            elif i!=workhash:labels.append('unstaged')
            safe,n=scrub(source);redactions+=n
            if safe=='[withheld]':raise Refused('withheld')
            if isgit and labels and (b or i):
                old,n1=scrub(blob(root,b)); middle,n2=scrub(blob(root,i)) if i!=b else (old,0)
                redactions+=n1+n2
                hunks=[];more=[]
                for title,u,v in [('staged',old,middle),('unstaged',middle,safe)]:
                    if u!=v:
                        first,*rest=diff_parts(title,u,v);hunks.append(first);more+=rest
                if hunks:patches[rel]=['\n'.join(hunks),*more];removed[rel]=sum(len(removed_lines(x)) for x in patches[rel])
            total+=len(source.encode());texts[rel]=safe.splitlines()
            entries[rel]=dict(sha256=digest(source) if raw is not None else None,index=i,base=b,state=labels)
            changed=bool(labels and isgit)
            if changed:
                symbols.add(P(rel).stem)
                symbols.update(re.findall(r'(?:def|class|function|interface|func|struct|const)\s+(\w{3,})',safe)[:24])
            historical=bool(re.search(r'(?i)\b(archived|obsolete|superseded|deprecated)\b',safe[:240]))
            scores[rel]=-100000*historical+100*changed+25*('test' in rel.lower())+sum(12*(t in rel.lower())+2*(t in safe[:3200].lower()) for t in terms)
        except (UnicodeError,Refused,OSError):counts['unsafe_unreadable_or_large']+=1
    if isgit and (head,branch,base,idx,extra)!=gitinfo(root):raise Refused('Git state changed during capture')
    if refresh:
        snap=digest(pack([head,branch,entries,c.get('exclude'),c.get('boundaries')]))
        return dict(files=entries,snapshot=snap,stamps=stamps,reused=reused),{},texts
    if symbols:
        rx=re.compile(r'\b(?:'+'|'.join(re.escape(x) for x in sorted(symbols)[:150])+r')\b')
        for rel,lines in texts.items():
            if rx.search('\n'.join(lines)):scores[rel]+=22
    order=sorted(entries,key=lambda k:(-scores[k],k))
    if scope=='changes' and isgit:
        order=[k for k in order if entries[k]['state'] or scores[k]>=22] if any(v['state'] for v in entries.values()) else []
        # Follow imports one step, so unchanged code that the changed files and their tests use is shown too.
        used='\n'.join(l for k in order for l in texts[k] if re.search(r'^\s*(?:import|from|use|using|#include|@import)\b|\brequire\s*\(|\bimport\s*\(|^\s*(?:export|\}).*\bfrom\b',l))
        order+=[k for k in sorted(entries,key=lambda k:(-scores[k],k)) if k not in order and len(P(k).stem)>2 and re.search(r'\b'+re.escape(P(k).stem)+r'\b',used)]
    if previous:order.sort(key=lambda k:entries[k]==previous.get(k))
    snap=digest(pack([head,branch,entries,c.get('exclude'),c.get('boundaries')]))
    inventory=[]
    few=scope=='changes' and isgit          # a review of a change needs the names around it, not a tour of the project
    for name in order[:20 if few else 60]:
        if len(pack(inventory+[name]).encode())>(700 if few else 1800):break
        inventory.append(name)
    budget=c['context_tokens']*3-7200
    content=[];ranges={};pages=[[]];size=0
    for rel in order:
        lines=texts[rel];part,*more=patches.get(rel) or ['']
        for start in range(0,max(1,len(lines)),90):
            block={'path':rel,'state':entries[rel]['state'],'lines':[]}
            if start==0 and part:block['changes']=part
            for no,l in enumerate(lines[start:start+90],start+1):
                block['lines'].append(f'{no} {l}')
            # Split unusually long blocks without silently discarding their trailing lines.
            pending=[(start+1,block)]
            if start==0:pending+=[(1,{'path':rel,'state':entries[rel]['state'],'lines':[],'changes':x}) for x in more]
            while pending:
                at,piece=pending.pop(0)
                weight=len(pack(piece).encode())
                if weight>budget and len(piece['lines'])>1:
                    mid=len(piece['lines'])//2
                    tail=dict(piece,lines=piece['lines'][mid:]);tail.pop('changes',None)
                    pending[:0]=[(at,dict(piece,lines=piece['lines'][:mid])),(at+mid,tail)]
                    continue
                if size+weight>budget and pages[-1]:pages.append([]);size=0
                size+=weight;pages[-1].append((rel,at,piece))
    if not 0<=batch<len(pages):raise Refused('batch unavailable')
    chosen=pages[batch] if requested is None else []
    for request in (requested or [])[:5]:
        k=request['path'];a=max(1,request['line']-8)
        if k in texts and a<=len(texts[k]):
            chosen.append((k,a,dict(path=k,lines=[f'{j} {l}' for j,l in enumerate(texts[k][a-1:a+20],a)])))
    for k,a,block in chosen:
        while block['lines'] and len(pack(block).encode())>budget:block['lines'].pop()
        if len(pack(block).encode())>budget:counts['budget']+=1;continue
        budget-=len(pack(block).encode());content.append(block)
        if not block['lines'] and texts[k]:continue          # removed lines only
        ranges.setdefault(k,[]).append([a,max(a,a+len(block['lines'])-1)])
    manifest=dict(project=identity(root),timestamp=time.time(),snapshot=snap,head=head,branch=branch,
        files=entries,stamps=stamps,ranges=ranges,removed=removed,omissions=dict(counts),redactions=redactions,batch=batch,batches=len(pages),inventory=len(entries))
    return manifest,dict(excerpts=content,inventory=inventory,plan='changes, tests, callers and task matches first'),texts

def verify(texts,ranges):
    checks=[]
    for path in ranges:
        if path.endswith('.py'):
            try:ast.parse('\n'.join(texts[path]));out='syntax parsed'
            except (SyntaxError,ValueError,RecursionError) as e:out=f'syntax issue or redaction at {getattr(e,"lineno",0)}'
            checks.append([path,out])
    return checks[:60]

def constants_checks(texts,ranges):
    """Evaluate only literal comparisons in a tiny, pure subset. No eval/import."""
    import operator
    ops={ast.Lt:operator.lt,ast.LtE:operator.le,ast.Gt:operator.gt,ast.GtE:operator.ge,ast.Eq:operator.eq,ast.NotEq:operator.ne}
    trees={};result=[]
    def number(x):return isinstance(x,ast.Constant) and type(x.value) in (int,float)
    for k in ranges:
        if k.endswith('.py'):
            try:trees[k]=ast.parse('\n'.join(texts[k]))
            except (SyntaxError,ValueError,RecursionError):pass
    for k,t in trees.items():
        imports={}
        for a in t.body:
            if isinstance(a,ast.ImportFrom) and a.module and a.level==0:
                for y in a.names:imports[y.asname or y.name]=(a.module.replace('.','/')+'.py',y.name)
            if not isinstance(a,ast.Assert):continue
            exp=a.test;neg=isinstance(exp,ast.UnaryOp) and isinstance(exp.op,ast.Not)
            if neg:exp=exp.operand
            if not (isinstance(exp,ast.Call) and isinstance(exp.func,ast.Name) and exp.func.id in imports and len(exp.args)==1 and not exp.keywords and number(exp.args[0])):continue
            path,name=imports[exp.func.id]
            if path not in trees:continue
            defs=trees[path].body
            if len(defs)!=1 or not isinstance(defs[0],ast.FunctionDef):continue
            d=defs[0]
            if d.name!=name or d.decorator_list or len(d.args.args)!=1 or len(d.body)!=1 or not isinstance(d.body[0],ast.Return):continue
            e=d.body[0].value
            if not (isinstance(e,ast.Compare) and len(e.ops)==1 and type(e.ops[0]) in ops and isinstance(e.left,ast.Name) and e.left.id==d.args.args[0].arg and number(e.comparators[0])):continue
            x=exp.args[0].value
            actual=ops[type(e.ops[0])](x,e.comparators[0].value)
            result.append(dict(source=path,line=e.lineno,test=k,assertion=a.lineno,argument=x,actual=actual,expected=not neg,passed=actual!=neg,method='static literal comparison only'))
    return result[:30]

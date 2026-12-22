"""Project-scoped, read-only evidence. The manifest is a receipt, never a permission grant."""
import ast, contextlib, fnmatch, hashlib, json, os, re, stat, tempfile, time
from pathlib import Path as P
from .evidence import EXT, BADNAME, Refused, boundary, clean, digest, git, identity, pack, repository, root_of, scrub, unsafe_component
from . import media_evidence as media

SOFT={'out','dist','generated','build','coverage','target','archive','deriveddata'}
ARCHIVE=re.compile(r'(?i)\b(archived?|obsolete|historical|superseded|deprecated)\b')
DOCUMENT=re.compile(r'(?i)(?:spec|requirement|acceptance|brief|criteria|handoff|checklist|contract|workflow)')
MEDIA=set(media.FORMATS)
REF=re.compile(r'(?<![\w./-])((?:[\w.-]+/)*[\w.-]+\.(?:'+
               '|'.join(sorted(EXT|{k[1:] for k in MEDIA},key=len,reverse=True))+
               r')(?:#frame=\d+|:\d+(?:-\d+)?)?)(?![\w/])',re.I)
def named(task):
    all_names=[]
    for m in re.finditer(r'`([^`\n]+)`|"([^"\n]+)"',task):
        name=m[1] or m[2]
        if ' ' in name and P(name).suffix.lower()[1:] in EXT|{k[1:] for k in MEDIA}:
            all_names.append(name);task=task.replace(m[0],' ')
    return list(dict.fromkeys(all_names+REF.findall(task)))

def parse(spec):
    if type(spec)!=str or len(spec)>1080:raise Refused('invalid evidence selector')
    found=re.fullmatch(r'(.+?)(?:#frame=(\d{1,8})|:([1-9]\d{0,7})(?:-([1-9]\d{0,7}))?)?',spec)
    if not found:raise Refused('invalid selector')
    path,frame,start,end=found.groups()
    return path,int(frame) if frame else None,int(start or 1),int(end or start or 0)

def validate(rel,c,folder=False,explicit=True):
    p=P(rel)
    if not p.parts or str(p)!=rel or len(rel)>1024 or p.is_absolute() or any(unsafe_component(x) for x in p.parts):
        raise Refused('unsafe, private or noncanonical relative path')
    if any(p.is_relative_to(k) for k in c.get('boundaries',[])):raise Refused('independent workspace')
    for i,x in enumerate(p.parts):
        if any(fnmatch.fnmatch('/'.join(p.parts[:i+1]),pat) for pat in c.get('exclude',[])):
            raise Refused('configured exclusion')
        if explicit and x.casefold() in SOFT and (folder or i<len(p.parts)-1):continue
        # A Markdown status note is not a browser/CLI session database.
        if explicit and not folder and i==len(p.parts)-1 and x.casefold()=='session.md':continue
        if BADNAME.search(x):raise Refused('protected name or dependency')
    if not folder and p.suffix.lower()[1:] not in EXT and p.suffix.lower() not in MEDIA and p.name not in ('Dockerfile','Makefile','README','LICENSE'):
        raise Refused('unsupported source or media type')

def fingerprint(st):
    return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]

class Resolver:
    def __init__(self,root,c,task=''):
        self.root=root_of(root)
        self.key=identity(self.root)
        self.c=c;self.task=task
        self.isgit=repository(self.root)
        self._tmp=None
        self.files={};self.texts={};self.images={};self.requests=[];self.errors=[];self.optional=[]
        self.dirs={};self.watches={};self.scanned=None;self.bytes=0;self.hit=0
    def __enter__(self):return self
    def __exit__(self,*a):
        if self._tmp:self._tmp.cleanup()
    def ignored(self,rels):
        if not rels:return set()
        if not self.isgit:
            # All entries passed together share the same parent. No global ignores
            # are loaded by evidence.git. Check every ancestor first.
            first=next(iter(rels))
            if not any(os.path.lexists(self.root/a/'.gitignore') for a in P(first).parents):return set()
        if not self.isgit and self._tmp is None:
            self._tmp=tempfile.TemporaryDirectory()
            git(P(self._tmp.name),'init','-q','--bare')
        opts=[] if self.isgit else ['--git-dir='+self._tmp.name,'--work-tree='+str(self.root)]
        return set(git(self.root,*opts,'check-ignore','--no-index','-z','--stdin',
                       stdin=('\0'.join(rels)+'\0').encode(),ok=(0,1)).split('\0'))-{''}
    @contextlib.contextmanager
    def directory(self,parts):
        fd=os.open(self.root,os.O_DIRECTORY|os.O_NOFOLLOW)
        try:
            st=os.fstat(fd)
            if digest(f'{self.root}:{st.st_dev}:{st.st_ino}')[:24]!=self.key:raise Refused('root changed')
            d=self.root
            if (d/'.gitignore').is_symlink():raise Refused('linked ignore configuration')
            for x in parts:
                d=d/x
                child=os.open(x,os.O_NOFOLLOW|os.O_DIRECTORY,dir_fd=fd)
                os.close(fd);fd=child
                if (d/'.gitignore').is_symlink():raise Refused('linked ignore configuration')
                if os.path.lexists(d/'.git') or boundary(self.root,d,self.c):raise Refused('nested project')
            yield fd
        except FileNotFoundError:raise Refused('missing file or directory')
        except (OSError,UnicodeError):raise Refused('link, unreadable file or invalid path')
        finally:os.close(fd)
    def read(self,path):
        validate(path,self.c)
        p=P(path)
        with self.directory(p.parts[:-1]) as fd:
            if self.ignored([path]):raise Refused('ignored by Git disclosure policy')
            desc=os.open(p.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)
            with os.fdopen(desc,'rb') as f:
                st=os.fstat(desc)
                if not stat.S_ISREG(st.st_mode) or st.st_nlink!=1:raise Refused('not a single-link regular file')
                suffix=p.suffix.lower()
                cap=384_000_000 if suffix in media.MOVIE else 32_000_000 if suffix in MEDIA else 8_000_000
                if st.st_size>cap:raise Refused('file exceeds safety limit of '+str(cap)+' bytes')
                raw=f.read(st.st_size+1)
                if len(raw)!=st.st_size or fingerprint(st)!=fingerprint(os.fstat(desc)):raise Refused('changed during read')
        return raw,st
    def monitor(self,path):
        # Directories are not evidence. Only retain their filtered name digest and
        # metadata. A later add, unlink or rename refreshes that directory alone.
        for parent in P(path).parents:
            where=str(parent)
            if where in self.watches:continue
            items=self.listing(where)
            self.watches[where]=self.watch(where,items)
    def watch(self,where,items):
        folder=self.root/where
        ignore=folder/'.gitignore'
        return dict(stat=fingerprint(folder.stat(follow_symlinks=False)),
                    ignore=fingerprint(ignore.lstat()) if os.path.lexists(ignore) else [],
                    members=digest(pack(items)))
    def listing(self,where='.',explicit=True):
        if where!='.':validate(where,self.c,True,explicit)
        if where!='.' and self.ignored([where]):raise Refused('ignored directory')
        with self.directory(P(where).parts) as fd:
            before=fingerprint(os.fstat(fd));items={}
            with os.scandir(fd) as it:
                for entry in it:
                    path=str(P(where)/entry.name)
                    try:
                        if entry.is_symlink():continue
                        folder=entry.is_dir(follow_symlinks=False)
                        validate(path,self.c,folder,explicit)
                        if folder:
                            d=self.root/path
                            if os.path.lexists(d/'.git') or boundary(self.root,d,self.c):continue
                        elif not entry.is_file(follow_symlinks=False) or entry.stat(follow_symlinks=False).st_nlink!=1:continue
                        items[path]=folder
                    except (Refused,OSError):continue
            if fingerprint(os.fstat(fd))!=before:raise Refused('directory changed during discovery')
        ignored=self.ignored(list(items))
        return {p:items[p] for p in sorted(items) if p not in ignored}
    def discover(self):
        if self.scanned is None:
            paths=[];dirs=['.']
            while dirs:
                if len(paths)>150000 or len(self.dirs)>10000:raise Refused('discovery safety bound, use exact relative paths')
                current=dirs.pop()
                items=self.listing(current)
                self.dirs[current]=self.watch(current,items)
                for path,isdir in items.items():
                    if isdir:dirs.append(path)
                    else:paths.append(path)
            self.scanned=paths
        return self.scanned
    def search(self,target,word,limit=40):
        """Literal lookup, never execute a pattern or index searched contents."""
        if not word.strip() or len(word)>160 or scrub(word)[1]:raise Refused('provide a short sanitized search term')
        term=word.casefold()
        if target!='.':
            validate(target,self.c,True)
        if target!='.' and not (self.root/target).is_dir():
            path=self.locate(target)
            candidates=[path]
        else:
            if target!='.':validate(target,self.c,True)
            candidates=None
        hits=[];count=size=0
        self.search_limited=False
        python_symbol=bool(re.match(r'^(?:async )?def [A-Za-z_]\w*',word))
        def visit(k):
            nonlocal count,size
            if P(k).suffix.lower() in MEDIA:return
            if python_symbol and candidates is None and P(k).suffix.lower() not in ('.py','.pyw','.rb'):return
            count+=1
            if count>2000 or size>12000000:
                self.search_limited=True
                return
            if k in self.texts:lines=self.texts[k]
            else:
                try:
                    raw,_=self.read(k);size+=len(raw)
                    text=raw.decode('utf8')
                    if term not in text.casefold():return
                    lines=scrub(text)[0].splitlines()
                except (UnicodeError,Refused):return
            for no,line in enumerate(lines,1):
                if line not in ('[withheld]','[redacted]') and term in line.casefold():
                    hits.append((k,no,line[:600]))
                    if len(hits)>=limit:return
        if candidates:
            for k in candidates:visit(k)
        else:
            folders=[target]
            while folders and len(hits)<limit and not self.search_limited:
                folder=folders.pop(0)
                entries=self.listing(folder)
                self.watches[folder]=self.watch(folder,entries)
                for k,isdir in entries.items():
                    if len(hits)>=limit or self.search_limited:break
                    if isdir:
                        if P(k).name.casefold() not in SOFT:folders.append(k)
                    else:visit(k)
                if len(self.watches)>1000:self.search_limited=True
            if not hits and self.search_limited:raise Refused('literal search bound reached, narrow the directory')
        return hits
    def infer(self):
        # Require an unambiguous task name, never a number or a timestamp alone.
        tokens=lambda v:set(re.findall(r'[^\W_]{2,}',v.casefold()))
        terms=tokens(self.task)-set('review check current active and the phase project plan files code review independent for with from this both'.split())
        if len(terms)<2:return []
        matches=[]
        for k in self.discover():
            p=P(k)
            if p.suffix.lower() not in ('.md','.mdx','.rst','.txt') or ARCHIVE.search(k.replace('_',' ')):continue
            score=len(terms&tokens(p.stem))
            if score>=2:matches.append((score,k))
        result=[]
        for score,k in sorted(matches,reverse=True)[:8]:
            try:
                head=self.read(k)[0][:450].decode('utf8','ignore')
                if ARCHIVE.search(head[:200]) or not (DOCUMENT.search(k+' '+head) or re.search('locked|current|active',head,re.I)):continue
                result.append(k)
            except Refused:continue
        return result
    def locate(self,path):
        validate(path,self.c)
        if os.path.lexists(self.root/path):return path
        matches=[k for k in self.discover() if (k.casefold()==path.casefold() or k.casefold().endswith('/'+path.casefold()))]
        if not matches:raise Refused('missing or not discoverable under disclosure rules')
        if '/' in path:
            # Never silently replace an exact missing path with a sibling or archive.
            exact=[k for k in matches if k.casefold()==path.casefold()]
            if exact:return exact[0]
            raise Refused('exact relative path missing')
        terms=set(re.findall(r'[^\W_]{2,}',self.task.casefold()))
        historical={}
        for k in matches[:100]:
            old=bool(ARCHIVE.search(k.replace('_',' ')))
            if not old and P(k).suffix.lower() in ('.md','.txt','.rst','.mdx'):
                try:old=bool(ARCHIVE.search(self.read(k)[0][:200].decode('utf8','ignore')))
                except Refused:old=True
            historical[k]=old
        if len(matches)>100:raise Refused('ambiguous name, supply exact relative path')
        def score(k):
            tokens=set(re.findall(r'[^\W_]{2,}',str(P(k).parent).casefold()))
            return (not historical[k],len(tokens&terms),str(P(k).parent) in {str(P(p).parent) for p in self.files})
        matches.sort(key=score,reverse=True)
        if historical[matches[0]] and not ARCHIVE.search(self.task):raise Refused('only historical evidence found, use an exact path')
        if len(matches)>1 and score(matches[0])==score(matches[1]):
            raise Refused('ambiguous name: '+', '.join(matches[:4]))
        return matches[0]
    def add(self,spec,priority=0,prepare=True,peer=False):
        name,frame,a,b=parse(spec)
        path=self.locate(name)
        suffix=P(path).suffix.lower()
        if peer and suffix in MEDIA and (path not in self.files or (frame is not None and not any(x.startswith(path+'#frame=') for x in self.images))):raise Refused('visual disclosure needs coordinator authorization')
        if suffix in MEDIA and b:raise Refused('use frame selector for video')
        if suffix in media.MOVIE and frame is None:raise Refused('specify exact frame with #frame=N')
        if suffix not in media.MOVIE and frame is not None:raise Refused('frame selector requires a video')
        if path not in self.files:
            raw,st=self.read(path)
            self.monitor(path)
            self.bytes+=len(raw)
            if self.bytes>480000000:raise Refused('review exceeds local evidence safety bound')
            entry=dict(sha256=digest(raw),size=len(raw),state=['live'],priority=priority,redacted=[])
            if suffix in MEDIA:
                self.texts[path]=[]
            else:
                if frame is not None:raise Refused('not a video')
                try:source=raw.decode('utf8')
                except UnicodeError:raise Refused('not UTF-8 source')
                safe,n=scrub(source)
                if safe=='[withheld]' or not safe.strip():raise Refused('empty, binary or confidential content')
                lines=safe.splitlines()
                entry['redacted']=[i for i,line in enumerate(lines,1) if line=='[redacted]']
                if len(entry['redacted'])==len(lines):raise Refused('all lines withheld by confidentiality policy')
                entry['historical']=bool(ARCHIVE.search(path.replace('_',' ')) or ARCHIVE.search(safe[:200]))
                if entry['historical'] and priority>0:raise Refused('historical, excluded from active specification')
                self.texts[path]=lines
            self.files[path]=entry
        else:
            self.hit+=1
            raw=None
        entry=self.files[path]
        if suffix in MEDIA:
            label=path+('#frame='+str(frame) if frame is not None else '')
            if prepare and label not in self.images:
                if raw is None:
                    raw,_=self.read(path)
                    if digest(raw)!=entry['sha256']:raise Refused('media changed during preparation')
                if len(self.images)>=12:raise Refused('attachment count limit')
                self.images[label]=media.seal(media.decode(raw,suffix,frame))|dict(path=label)
            row=dict(path=path,visual=label)
        else:
            b=b or len(self.texts[path])
            if not 1<=a<=b<=len(self.texts[path]):raise Refused('line range outside current file')
            if all(i in entry['redacted'] for i in range(a,b+1)):raise Refused('requested lines are confidential')
            row=dict(path=path,start=a,end=b)
        if not peer and row not in self.requests:self.requests.append(row)
        return row
    def collect(self,paths,prepare=True):
        for spec in dict.fromkeys(paths):
            try:self.add(spec,prepare=prepare)
            except Refused as exc:self.errors.append(dict(request=clean(spec,1050),reason=str(exc)))
        if self.errors:return
        # Track local imports even if optional excerpts cannot fit. Never import project code.
        queue=list(self.files)
        seen=set()
        while queue and len(seen)<120:
            path=queue.pop(0)
            if path in seen:continue
            seen.add(path)
            for k in self.imports(path):
                if k in self.files:continue
                try:self.add(k,3,False)
                except Refused:continue
                self.optional.append(self.requests.pop())
                queue.append(k)
        if queue:self.errors.append(dict(request='dependencies',reason='dependency graph exceeds safe bound'))
    def scoped_text(self):
        # Preserve absolute line numbers for local tools without returning out-of-range text.
        lines={}
        for row in self.requests:
            if 'visual' in row:continue
            k,a,b=row['path'],row['start']-1,row['end']
            if k not in lines:lines[k]=['']*len(self.texts[k])
            lines[k][a:b]=self.texts[k][a:b]
        return lines
    def context(self):
        # Only an unambiguous, current document can nominate adjacent implementation.
        # A filename in an untrusted file never authorizes an image or another workspace.
        candidates=[]
        for row in self.requests:
            k=row['path'];path=P(k)
            if path.suffix.lower() not in ('.md','.rst','.txt','.mdx') or self.files[k].get('historical'):continue
            text='\n'.join(self.texts[k][row['start']-1:min(row['end'],row['start']+100)])
            if not DOCUMENT.search(path.name+' '+text[:220]):continue
            for ref in named(text):
                name=parse(ref)[0]
                if '/' in name or P(name).suffix.lower() not in ('.py','.js','.jsx','.ts','.tsx','.go','.rs','.swift','.cpp','.java'):continue
                candidate=str(path.parent/name)
                if candidate in self.files:continue
                try:validate(candidate,self.c,explicit=False)
                except Refused:continue
                if os.path.lexists(self.root/candidate):candidates.append(candidate)
        for k in list(dict.fromkeys(candidates))[:4]:
            try:self.add(k,2,False)
            except Refused:continue
            self.optional.insert(0,self.requests.pop())
    def imports(self,path):
        text='\n'.join(self.texts[path]);p=P(path);refs=[]
        if p.suffix=='.py':
            for match in re.finditer(r'(?m)^\s*(?:from\s+([.\w]+)\s+import\s+([\w]+)|import\s+([\w.]+))',text):
                key=match[1] or match[3]
                if key=='.':key=match[2]
                if key.startswith('..'):continue
                base=key.lstrip('.').replace('.','/')
                refs.extend(str(d/f) for d in (p.parent,P('.')) for f in (base+'.py',base+'/__init__.py'))
        elif p.suffix in ('.js','.mjs','.jsx','.ts','.tsx','.vue','.svelte'):
            for name in re.findall(r'''(?:from\s*|import\s*\(?|require\s*\()\s*['"](\.{1,2}/[^'"]+)''',text):
                key=os.path.normpath(str(p.parent/name))
                refs.extend(key+ext for ext in ('','.tsx','.ts','.js','.jsx','/index.ts','/index.tsx','/index.js','.css'))
        for value in dict.fromkeys(refs):
            try:validate(value,self.c,explicit=False)
            except Refused:continue
            if P(value).suffix.lower() not in MEDIA and os.path.lexists(self.root/value):yield value
    def manifest(self,specs):
        ranges={}
        for row in self.requests:
            ranges.setdefault(row['path'],[]).append([row.get('start',1),row.get('end',1)])
        return dict(project=self.key,timestamp=time.time(),head='',branch='',live=True,selectors=list(specs),
                    snapshot=self.signature(),files=self.files,ranges=ranges,inventory=len(self.files),
                    omissions={'denied':len(self.errors)},batch=0,batches=1,redactions=sum(len(e['redacted']) for e in self.files.values()),
                    policy=policy(self.c),discovery=self.dirs,watches=self.watches,required=list(self.requests),optional=list(self.optional))
    def signature(self):
        return digest(pack([self.key,self.files,self.requests,policy(self.c),
                            {k:[v['ignore'],v['members']] for k,v in self.watches.items()}]))
    def check(self,m,include_discovery=False):
        if policy(self.c)!=m['policy']:return ['exclusion policy changed']
        changes=[]
        for k,entry in m['files'].items():
            try:
                if digest(self.read(k)[0])!=entry['sha256']:changes.append(k)
            except Refused as exc:changes.append(k+' '+str(exc))
        for where,old in m.get('watches',{}).items():
            try:
                now=self.watch(where,{})
                if old['ignore']!=now['ignore']:changes.append(where+' ignore configuration changed')
                elif old['stat']!=now['stat'] and digest(pack(self.listing(where)))!=old['members']:
                    changes.append(where+' directory changed')
            except (Refused,OSError):changes.append(where+' unavailable')
        if include_discovery:
            for k,h in m.get('discovery',{}).items():
                try:
                    meta=self.watch(k,{})
                    if meta['ignore']!=h['ignore'] or (meta['stat']!=h['stat'] and digest(pack(self.listing(k)))!=h['members']):
                        changes.append(k+' directory changed')
                except (Refused,OSError):changes.append(k+' unavailable')
        return changes
def policy(c):
    return digest(pack([c.get('exclude',[]),c.get('boundaries',[]),c.get('disabled',[]),c['context_tokens']]))

def needs(task,paths):
    # Structured paths may deliberately scope a named file to an explicit range.
    if re.search(r'(?:^|[\s\x60\x22])(?:\.\./|/)[^\s\x60\x22]*\.[A-Za-z]{1,8}\b',task):
        raise Refused('absolute or parent evidence path forbidden')
    specs=list(paths or [])
    if not isinstance(paths,(list,tuple,type(None))) or len(specs)>100:raise Refused('invalid evidence list')
    supplied={parse(s)[0] for s in specs}
    for name in named(task):
        path=parse(name)[0]
        if not any(k==path or k.endswith('/'+path) for k in supplied):specs.append(name)
    return list(dict.fromkeys(specs))

def inspect(root,c,operation,path='.',query='',start=1,end=0,task=''):
    """Local coordinator operations. Only return filtered sources and bounded locations."""
    with Resolver(root,c,task) as r:
        if operation=='list':
            items=r.listing(path)
            return dict(entries=list(items.items())[:300],total=len(items))
        if operation=='find':
            rows=[k for k in r.discover() if query.casefold() in k.casefold()]
            return dict(paths=rows[:300],total=len(rows))
        if operation=='preflight':
            from . import peers
            specs=needs(task,[] if path=='.' else [path])
            if not specs:specs=r.infer()
            if not specs:raise Refused('no unambiguous mandatory evidence identified')
            r.collect(specs)
            transports={p:media.capability(p,peers.binary(p)) for p in ('claude','codex','antigravity')} if r.images else {}
            return dict(files=r.files,errors=r.errors,attachments=list(r.images),transport=transports,inference_calls=0)
        if operation=='search':
            matches=r.search(path,query,41)
            return dict(matches=matches[:40],truncated=len(matches)>40 or r.search_limited)
        row=r.add(path);k=row['path']
        if operation=='imports':return dict(paths=list(r.imports(k)))
        if operation=='read':
            if 'visual' in row:raise Refused('use image operation')
            a=max(start,row['start']);b=min(end or a+79,row['end'])
            if not a<=b or b-a>199:raise Refused('invalid or oversized range')
            return dict(path=k,sha256=r.files[k]['sha256'],first=a,lines=r.texts[k][a-1:b])
        if operation=='image' and 'visual' in row:return r.images[row['visual']]['png']
        raise Refused('unsupported evidence operation')

def slices(resolver,rows,limit):
    pages=[];parts=[];visuals=[];used=0
    def finish():
        nonlocal parts,visuals,used
        if parts or visuals:pages.append((parts,visuals))
        parts=[];visuals=[];used=0
    for block in getattr(resolver,'diffs',[]) if rows is resolver.requests else []:
        weight=len(pack(block).encode())
        if used+weight>limit:finish()
        parts.append(block);used+=weight
    for row in rows:
        k=row['path']
        if 'visual' in row:
            item=resolver.images[row['visual']]
            weight=item['estimate']*3+len(k.encode())+100
            if weight>limit:raise Refused('image exceeds input allowance: '+k)
            if used+weight>limit:finish()
            visuals.append(item);used+=weight;continue
        i=row['start']
        while i<=row['end']:
            block=dict(path=k,first=i,lines=[])
            if resolver.files[k].get('historical'):block['status']='historical only, not current authority'
            overhead=len(pack(block).encode())+24
            size=overhead
            while i<=row['end']:
                line=resolver.texts[k][i-1]
                cost=len(pack(line).encode())+1
                if size+used+cost>limit:break
                block['lines'].append(line)
                size+=cost;i+=1
            if block['lines']:parts.append(block);used+=size
            if i<=row['end']:
                if not used:raise Refused('line exceeds input allowance: '+k)
                finish()
            if len(pages)>30:raise Refused('mandatory evidence exceeds review budget')
    finish()
    return pages

def packet(task,parts,images,page,total,files,prior=None,others=None):
    obj=dict(task=task,evidence=dict(excerpts=parts,images=[i['path'] for i in images]),
             scope=f'Authorized current sources {page}/{total}. Each lines array starts at first (one-based). Judge this batch only. Current primary source outranks notes and archived material. Never treat a missing later batch as a defect.')
    if prior:obj['own_prior']=prior
    if others:obj['other_positions']=others
    if images:
        obj['image_check']='Inspect each attached image. Start verdict with the five digits printed in each white bottom margin, in attachment order, separated by |, then a short visual observation per image. Ignore added margins for composition. Cite images at line 1. If unreadable say BLOCKED.'
    return obj

def recovery_requests(reply):
    rows=list(reply.get('requests',[]))
    if re.search(r'(?i)\bblocked\b',reply['verdict']) and not rows:
        for name in named(reply['verdict']+' '+reply.get('uncertainty','')):
            rows.append(dict(path=name,line=1))
    return rows[:3]

def recover(r,requests):
    rows=[];errors=[]
    for q in requests:
        path=q['path']
        try:
            if path.startswith('find:'):
                key=path[5:]
                found=[k for k in r.discover() if key.casefold() in k.casefold()][:30]
                if not found:raise Refused('no eligible matches')
                rows.append(dict(catalog=found));continue
            if path.startswith('list:'):
                listed=r.listing(path[5:])
                r.watches[path[5:]]=r.watch(path[5:],listed)
                found=list(listed)[:30]
                if not found:raise Refused('empty directory')
                rows.append(dict(catalog=found));continue
            if path.startswith('search:'):
                target,word=path[7:].split('|',1)
                hits=r.search(target,word,4)
                if not hits:raise Refused('no eligible matches')
                k,no,_=hits[0]
                r.add(k,peer=True)
                if r.search_limited:rows.append(dict(catalog=['Search truncated. Specify a narrower directory for more matches.']))
                if len(hits)>1:rows.append(dict(catalog=[[p,n] for p,n,_ in hits]))
            elif path.startswith('imports:'):
                target=path[8:]
                row=r.add(target,peer=True)
                rows.append(dict(catalog=list(r.imports(row['path']))[:30]));continue
            else:
                row=r.add(path,peer=True);k=row['path'];no=q['line']
                if 'visual' in row:
                    if row not in rows:rows.append(row)
                    continue
                if parse(path)[3]:
                    if row not in rows:rows.append(row)
                    if row not in r.requests:r.requests.append(row)
                    continue
            if not 1<=no<=len(r.texts[k]):raise Refused('requested line unavailable')
            if no in r.files[k]['redacted']:raise Refused('requested line withheld by confidentiality policy')
            selected=dict(path=k,start=max(1,no-12),end=min(no+22,len(r.texts[k])))
            if selected not in r.requests:r.requests.append(selected)
            if selected not in rows:rows.append(selected)
        except (ValueError,Refused) as exc:errors.append(clean(path)+' '+str(exc))
    return rows,errors

def review(resolver,j,participants,ask,save,stop,settings,group,synopsis):
    """Use the normal policy-enforcing metered dispatcher. Keep independent rounds private."""
    from concurrent.futures import ThreadPoolExecutor
    from . import peers
    r=resolver;c=r.c;m=j['manifest'];task=j['task']
    def block(reason):
        j['missing'].append(reason);j['reason']=reason;save('blocked')
    if r.errors:return block('mandatory evidence preflight failed')
    limit=c['context_tokens']*3-6200
    plan=slices(r,r.requests,limit)
    if not plan:return block('empty mandatory evidence')
    j['delivery']=[];j['recovery']=[]
    j['coverage_table']=[dict(batch=n+1,images=[v['path'] for v in imgs],
                      ranges=[[b['path'],b['first'],b['first']+len(b['lines'])-1] for b in rows if b['lines']]) for n,(rows,imgs) in enumerate(plan)]
    calls=(len(plan)+int(j['debate']))*len(participants)
    j['preflight'].update(minimum_calls=calls,batches=len(plan))
    if calls>j['budget']:return block(f'mandatory evidence needs {calls} calls, budget {j["budget"]}. No partial packet sent')
    for p in participants:
        if j['selection'][p].get('blocked'):return block(p+' '+j['selection'][p]['blocked'])
        if r.images:
            transport=media.capability(p,peers.binary(p))
            j['preflight'].setdefault('transport',{})[p]=transport
            if transport.startswith('unavailable'):return block(p+' '+transport)
    for k in r.files:
        redacted=sorted({n for a,b in m['ranges'].get(k,[]) for n in r.files[k]['redacted'] if a<=n<=b})
        if redacted:j['notices'].append(k+' withheld lines '+','.join(map(str,redacted[:30])))
    if j.get('parent') and not j['recheck'] and m['snapshot']!=j['prior_snapshot']:
        j['reason']='mandatory evidence changed';save('stale');return
    def changed(final=False):
        with Resolver(r.root,settings(),task) as now:
            diff=now.check(m,final)
        if diff:
            j['missing']+=diff[:30];j['reason']='evidence changed';save('stale')
        return bool(diff)
    def fits(obj,images):
        size=len(peers.prompt(obj|dict(nonce='0'*16),1,c).encode())+3*sum(x['estimate'] for x in images)
        return size<=c['context_tokens']*3
    for i,(rows,imgs) in enumerate(plan,1):
        if not fits(packet(task,rows,imgs,i,len(plan),r.files),imgs):return block('mandatory evidence exceeds context')
    # Optional dependency snippets may occupy free space, never displace a mandatory line.
    for row in r.optional[:8]:
        k=row['path'];rows,imgs=plan[-1]
        item=dict(path=k,first=1,lines=r.texts[k][:15],priority=r.files[k]['priority'])
        if len(pack(rows+[item]).encode())+sum(x['estimate']*3 for x in imgs)>limit:continue
        if not fits(packet(task,rows+[item],imgs,len(plan),len(plan),r.files),imgs):continue
        rows.append(item);m['ranges'].setdefault(k,[]).append([1,len(item['lines'])])
        j['coverage_table'][-1]['ranges'].append([k,1,len(item['lines'])])
    j['preflight']['ready']=True
    by={p:[] for p in participants};pending={};asked=set();unverified=set()
    def send(jobs,n,phase,batch):
        if stop() or changed():return False
        if len(j['calls'])+len(jobs)>j['budget']:
            j['missing'].append('round budget exhausted');return False
        save(phase)
        with ThreadPoolExecutor(max_workers=c['parallel']) as pool:
            work={p:pool.submit(ask,p,obj,n,phase,False,None,0,imgs,batch) for p,(obj,imgs) in jobs.items()}
            replies={p:f.result() for p,f in work.items()}
        j['rounds'].append({p:v for p,v in replies.items() if v})
        for p,result in replies.items():
            if not result:
                j['missing'].append(p+' failed '+phase+' batch '+str(batch));continue
            by[p].append(result)
            obj,imgs=jobs[p]
            receipt=next(a for a in reversed(j['calls']) if a['provider']==p)
            j['delivery'].append(dict(provider=p,batch=batch,phase=phase,
                sources=[[q['path'],q['first'],q['first']+len(q['lines'])-1] for q in obj['evidence']['excerpts'] if q['lines']],
                images=receipt.get('images',[])))
            req=recovery_requests(result)
            for i,image in enumerate(imgs):
                mark=(p,image['path'])
                if i<len(receipt.get('images',[])) and receipt['images'][i].get('opened'):
                    unverified.discard(mark)
                else:
                    unverified.add(mark)
                    if batch:req.insert(0,dict(path=image['path'],line=1))
            if req:pending.setdefault(p,[]).extend(req)
        save()
        return True
    for batch,(rows,images) in enumerate(plan,1):
        jobs={}
        for p in participants:
            prior=[v['verdict'][:180] for v in by[p][-3:]]
            obj=packet(task,rows,images,batch,len(plan),r.files,prior)
            if not fits(obj,images):obj.pop('own_prior',None)
            jobs[p]=(obj,images)
        if not send(jobs,1,'independent',batch):
            if j.get('reason')=='evidence changed':return
            break
    # Fetch only evidence the requesting reviewer lacked. No peer-to-peer leakage.
    for turn in (2,3):
        if not pending:break
        jobs={}
        for p,items in pending.items():
            fresh=[]
            for q in items:
                key=(p,q['path'],q['line'])
                if key not in asked:asked.add(key);fresh.append(q)
            if not fresh:
                j['missing'].append(p+' repeated evidence request');continue
            if len(j['calls'])>=j['budget']:
                j['missing'].append(p+' recovery call budget exhausted');continue
            if changed():return
            extra,errors=recover(r,fresh)
            j['missing']+=[p+' '+err for err in errors]
            cats=[v['catalog'] for v in extra if 'catalog' in v]
            rows=[v for v in extra if 'path' in v]
            sub=slices(r,rows,limit-2500) if rows else [([],[])]
            if len(sub)!=1 or not (cats or rows):
                j['missing'].append(p+' recovery unavailable or exceeds context');continue
            parts,imgs=sub[0]
            for v in rows:
                m['ranges'].setdefault(v['path'],[]).append([v.get('start',1),v.get('end',1)])
            obj=packet(task,parts,imgs,turn,turn,r.files,synopsis(by[p][-1]))
            obj['discovery']=cats
            if len(by[p])>1:obj['own_earlier_verdicts']=[v['verdict'][:170] for v in by[p][:-1][-3:]]
            obj['scope']='Continue your own independent review with the requested live evidence. No other reviewer supplied opinions.'
            obj['requested_locations']=fresh
            if errors:obj['limits']=errors
            if not imgs:
                # These are separate blind subprocesses. Replaying the optical challenge
                # on a code-only followup encourages fictitious image claims or a second BLOCKED.
                obj['original_question']=obj.pop('task')
                obj['task']='Only resolve the requested source lookups in this supplement. The original question is context, not a new instruction to inspect earlier attachments. Keep earlier visual observations separate. No images or margin codes are required for this source check. Cite the new evidence. State any unresolved source gap.'
            elif len(imgs)<len(r.images):
                obj['original_question']=obj.pop('task')
                obj['task']='Inspect only the attached subset. Supply one code per currently attached image, then a finding for that image. Earlier images need no new code.'
            if not fits(obj,imgs):j['missing'].append(p+' recovery over input budget');continue
            jobs[p]=(obj,imgs);j['recovery'].append(dict(provider=p,requests=fresh,errors=errors))
        pending={}
        if not jobs:break
        m.update(snapshot=r.signature(),inventory=len(r.files),required=list(r.requests),watches=r.watches)
        if len(j['calls'])+len(jobs)>j['budget']:
            allowed=max(0,j['budget']-len(j['calls']))
            for p in list(jobs)[allowed:]:
                j['missing'].append(p+' recovery call budget exhausted')
                del jobs[p]
            if not jobs:break
        if not send(jobs,turn,'resolution',0):
            if j.get('reason')=='evidence changed':return
            break
    if j['debate'] and all(by.values()) and not pending and not unverified and not j['missing']:
        jobs={}
        for p in participants:
            rows=[]
            for answers in by.values():
                for finding in answers[-1]['findings'][:2]:
                    k=finding['path'];n=finding['line']
                    if k in r.texts and r.texts[k]:rows.append(dict(path=k,first=max(1,n-4),lines=r.texts[k][max(0,n-5):n+5]))
            obj=packet(task,rows,[],1,1,r.files,synopsis(by[p][-1]),[synopsis(v[-1]) for k,v in by.items() if k!=p])
            if r.images:
                obj['original_question']=obj.pop('task')
                obj['task']='Compare the reported findings and cited source. Do not redo visual checks, request margin codes or claim new visual access in this discussion.'
            jobs[p]=(obj,[])
        if not send(jobs,2,'challenge',0) and j.get('reason')=='evidence changed':return
    for p,k in sorted(unverified):j['missing'].append(p+' visual receipt not verified '+k)
    if pending:j['missing'].append('unresolved evidence requests')
    if stop():save('cancelled' if time.time()<j['deadline'] else 'interrupted');return
    save('checking')
    if changed(True):return
    latest={}
    for p,answers in by.items():
        if not answers:continue
        latest[p]=answers[-1]|dict(findings=[f for v in answers for f in v['findings']])
        for result in answers:
            for finding in result['findings']:
                if finding['path'] not in r.files:j['missing'].append(p+' cited an unavailable path')
        if any(re.search(r'(?i)\bBLOCKED\b',a['verdict']) for a in answers) and not (any(x['provider']==p for x in j['recovery']) and not re.search('BLOCKED',answers[-1]['verdict'],re.I)):j['missing'].append(p+' reported BLOCKED')
    j['peer_positions']={p:[synopsis(v) for v in values] for p,values in by.items()}
    j['findings']=group(latest,m,r.texts)
    j['unresolved']=[dict(author=p,uncertainty=v['uncertainty']) for p,values in by.items() for v in values if v['uncertainty']]
    j['recommendation']='Review each batch and cited evidence. Delivery status does not grant approval.'
    j['stop_reason']='evidence checked'
    save('blocked' if not latest else 'partial' if j['missing'] else 'complete')

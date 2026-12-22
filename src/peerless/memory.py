"""Hash-keyed local syntax and dependency index. No project imports or source bodies stored."""
import ast, json, re, time, copy, operator
from pathlib import Path
from .evidence import digest,pack,clean,scrub,Refused,constants_checks

def init(db,days):
    db.execute('CREATE TABLE IF NOT EXISTS symbols(project TEXT,path TEXT,sha TEXT,data TEXT,updated REAL,PRIMARY KEY(project,path))')
    db.execute('CREATE TABLE IF NOT EXISTS facts(project TEXT,key TEXT,refs TEXT,updated REAL,PRIMARY KEY(project,key))')
    for table in ['symbols','facts']:db.execute('DELETE FROM '+table+' WHERE updated<?',(time.time()-days*86400,))

def describe(path,lines):
    names={};refs=set();markers=[]
    for i,line in enumerate(lines,1):
        if '[redacted]' in line:continue
        if re.search(r'^\s*(?:#{1,6} |assert\b|def test_|\d\d:\d\d|\[?ERROR\b|Traceback|\[\w+\]$)|\b(?:must|shall|required|contract|invariant|expected)\b',line,re.I):
            markers.append(i)
        m=re.match(r'\s*(?:(?:export|async|public|private)\s+)*(?:def|class|func|function|interface|const|let|struct|type)\s+(\w+)|\s*["\x27]?([\w.]+)["\x27]?\s*[:=]',line)
        if m:names[(m[1] or m[2])[:96]]=i
        refs.update(re.findall(r'\b[A-Za-z_]\w{2,60}\b(?=\s*\(|\.|\s+import)',line))
    if path.endswith('.py'):
        try:
            for n in ast.walk(ast.parse('\n'.join(lines))):
                if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):names[n.name]=n.lineno
                if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load):refs.add(n.id)
                if isinstance(n,ast.ImportFrom) and n.module:refs.add(n.module.split('.')[-1])
                if isinstance(n,ast.alias):refs.add(n.name.split('.')[-1])
        except (SyntaxError,ValueError,RecursionError):pass
    return dict(defs=dict(list(names.items())[:256]),refs=[digest(x)[:20] for x in sorted(refs)[:1024]],markers=markers[:200],lines=len(lines))
def update(store,m,texts):
    project=m['project'];now=time.time()
    with store.db() as db:
        old={r[0]:(r[1],json.loads(r[2])) for r in db.execute('SELECT path,sha,data FROM symbols WHERE project=?',(project,))}
        changed={k for k,v in m['files'].items() if k not in old or v['sha256']!=old[k][0]}|(old.keys()-texts.keys())
        nodes={}
        for k,lines in texts.items():
            if k not in changed:nodes[k]=old[k][1];continue
            nodes[k]=describe(k,lines)
            db.execute('INSERT OR REPLACE INTO symbols VALUES(?,?,?,?,?)',(project,k,m['files'][k]['sha256'],pack(nodes[k]),now))
        for k in old.keys()-texts.keys():db.execute('DELETE FROM symbols WHERE project=? AND path=?',(project,k))
        db.execute('UPDATE symbols SET updated=? WHERE project=?',(now,project))
        dependencies={k:set() for k in nodes}
        for graph in [nodes,{k:x[1] for k,x in old.items()}]:
            owners={}
            for k,item in graph.items():
                for name in [Path(k).stem,*item['defs']]:owners.setdefault(digest(name)[:20],set()).add(k)
            for k,item in graph.items():
                if k in dependencies:
                    for ref in item['refs']:dependencies[k].update(owners.get(ref,()))
                    dependencies[k].discard(k)
        invalid=set(changed)
        if any(Path(k).suffix in ('.json','.toml','.yaml','.yml','.sql','.proto') or 'config' in k.lower() for k in changed):invalid.update(nodes)
        while True:
            more={k for k,v in dependencies.items() if v&invalid}-invalid
            if not more:break
            invalid.update(more)
        if changed:
            for key,refs in db.execute('SELECT key,refs FROM facts WHERE project=?',(project,)).fetchall():
                if set(json.loads(refs))&invalid:db.execute('DELETE FROM facts WHERE project=? AND key=?',(project,key))
    m['memory']=dict(reparsed=len(changed&nodes.keys()),reused=len(nodes.keys()-changed),invalidated=sorted(invalid)[:80],invalidated_count=len(invalid))
    return nodes,dependencies,invalid

def local(task,m,texts,nodes,kind):
    terms=set(re.findall(r'[a-z_][\w.]{1,}',task.lower()))-set('show me where is the an find locate function method definition of list please count records summarize read extract this project file in for and to from'.split())
    rows=[]
    for k,lines in texts.items():
        for n,line in enumerate(lines,1):
            if not line.strip() or '[redacted]' in line:continue
            score=sum(10 for name,num in nodes[k]['defs'].items() if name.lower() in terms and num==n)
            score+=sum(3 for t in terms if t in line.lower())+sum(2 for t in terms if t==k.lower())
            if n in nodes[k]['markers']:score+=1
            if score:rows.append((-score,k,n))
    rows.sort()
    view=[dict(path=k,line=n) for _,k,n in rows[:10]]
    out=dict(evidence=view,eligible_files=len(nodes),source_lines=sum(len(lines) for lines in texts.values()),matches=len(rows))
    if re.search(r'\bcount\b',task,re.I):
        out['counts']={k:len(v) for k,v in texts.items() if k.lower() in terms}
        for k in list(out['counts']):
            if k.endswith('.json'):
                try:
                    arr=json.loads('\n'.join(texts[k]))
                    if isinstance(arr,list):out['counts'][k]=len(arr)
                except (ValueError,RecursionError):pass
    if re.search(r'\bdiff\b',task,re.I):out['changed']=[k for k,e in m['files'].items() if e['state']]
    return out

def tighten(blocks,core,nodes,texts,limit):
    """A file that half the project imports must not pull half the project into one request. Changed lines always stay.
    Of the other files only the places that name something from the change come along, while there is room. The rest is named."""
    names=set()
    for k,changed in core.items():
        starts=sorted((n,name) for name,n in nodes[k]['defs'].items())
        for i,(n,name) in enumerate(starts):
            if changed&set(range(n,starts[i+1][0] if i+1<len(starts) else len(texts[k])+1)):names.add(name.rsplit('.',1)[-1])
    uses=re.compile(r'\b(?:'+'|'.join(sorted(map(re.escape,names)))+r')\b') if names else None
    must=[];near=[]
    for b in blocks:
        k=b['path'];keep=set()
        if k in core:
            for i in core[k]:keep.update(range(i-3,i+4));keep.add(max((n for n in nodes[k]['defs'].values() if n<=i),default=i))
        elif uses:
            for i,l in enumerate(texts[k],1):
                if uses.search(l):keep.update(range(i-2,i+3))
        rows=[l for l in b['lines'] if int(l.split(' ',1)[0]) in keep]
        if rows or k in core and b.get('changes'):(must if k in core else near).append(b|dict(lines=rows))
    size=len(pack(must).encode());shown={b['path'] for b in must}
    for b in sorted(near,key=lambda b:('test' not in b['path'].lower(),len(b['lines']))):
        w=len(pack(b).encode())
        if size+w<=limit:must.append(b);size+=w;shown.add(b['path'])
    return must,sorted({b['path'] for b in blocks}-shown)

# Names that say little by themselves. They only count as a call or behind a dot, and never link files that do not import each other.
COMMON=set('self none true false return from import with test tests index main init name data value path text line lines type args file files list dict get set add run new key log map all start stop open close read write load save send next item items result results update create delete remove check state size count error'.split())
CONTROL='if|for|while|switch|catch|with|return|else|do|function|elif|match'
NAMED=re.compile(r'\b(def|class|function|func|fn|interface|struct|enum|trait|type|module)\s+(\w+)|^\s*(?:(?:public|private|protected|static|async|export|get|set)\s+)*(?!(?:'+CONTROL+r')\b)(\w+)\s*\([^;]*\)\s*(?::[^{;]*)?\{\s*$|\b(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:function|\()')
KINDS={'class','interface','struct','enum','trait','type','module'}
PROSE=re.compile(r'(?i)\.(?:md|markdown|rst|txt|adoc|html?|css|scss|svg)$')
def named(line):
    m=NAMED.search(line)
    return (('class' if m[1] in KINDS else 'function'),m[2] or m[3] or m[4]) if m else None
def scopes(lines):
    """For every line the classes and functions around it, outermost first, by indentation."""
    out=[];stack=[]
    for l in lines:
        body=l.lstrip();deep=len(l)-len(body)
        if body and body[0] not in ')]}#/*':          # a closing bracket belongs to what it closes
            while stack and stack[-1][0]>=deep:stack.pop()
            n=named(l)
            if n:stack.append((deep,*n))
        out.append([x[1:] for x in stack])
    return out
def word(names):
    plain=[re.escape(x) for x in sorted(names) if len(x)>3 and x.lower() not in COMMON];short=[re.escape(x) for x in sorted(names) if len(x)<=3 or x.lower() in COMMON]
    parts=([r'\b(?:'+'|'.join(plain)+r')\b'] if plain else [])+([r'\b(?:'+'|'.join(short)+r')\s*\(|\.(?:'+'|'.join(short)+r')\b'] if short else [])
    return '|'.join(parts) or r'(?!)'
def changed_names(ev,texts,changes):
    """What a change is about: the function around every changed line, or the constant, class or key on it, before and after. Then what
    else in the same file uses that, because a private helper is only visible from outside through the functions that call it.
    Returns those names, the names it is seen through, the classes around them, and files that import the module under a name of their own."""
    names=set();through=set();classes=set();importers=set()
    for k in sorted(changes&set(texts)):
        lines=texts[k];around=scopes(lines);own=set();at=0
        for l in '\n'.join(b.get('changes') or '' for b in ev['excerpts'] if b['path']==k).split('\n'):
            m=re.match(r'@@ .*?\+(\d+)',l)
            if m:at=int(m[1]);continue
            if l[:1] in ('+','-') and l[:3] not in ('+++','---'):
                inside=around[min(at,len(around))-1] if at and around else [];code=l[1:]
                functions=[n for kind,n in inside if kind=='function'];classes.update(n for kind,n in inside if kind=='class')
                own.update(functions[-1:])
                if functions and functions[-1].startswith('__') or not functions:own.update([n for kind,n in inside if kind=='class'][-1:])          # Invoice(...) calls __init__
                n=named(code)
                if code.lstrip()[:1] in ('@','#') or code.lstrip()[:2] in ('//','/*'):n=next(filter(None,map(named,lines[max(0,at-1):at+12])),None)          # a decorator or a comment belongs to what follows
                own.update([n[1]] if n else [])
                m=re.match(r'\s*(?:(?:export|const|let|var|final|static|public|private)\s+)*([A-Za-z_]\w*)\s*(?::[^=]*)?=(?!=)',code)
                if m and not functions:own.add(m[1])          # not a local variable
                own.update(re.findall(r'\.([A-Za-z_]\w*)\s*[-+*/|]?=(?!=)',code));own.update(re.findall(r'["\']([A-Za-z_][\w.-]{2,40})["\']\s*:',code))
                if re.search(r'\.(?:ya?ml|toml|ini|env|cfg|conf|properties)$',k):own.update(re.findall(r'^\s*([A-Za-z_][\w.-]*)\s*[:=]',code))
            if l[:1]!='-':at+=1
        own={x for x in own if not x.startswith('__')};reach=own
        for _ in range(2):
            if not reach or len(through)>40:break
            rx=re.compile(word(reach));reach={next((n for kind,n in reversed(around[i]) if kind=='function' and not n.startswith('__')),around[i][-1][1]) for i,l in enumerate(lines) if around[i] and rx.search(l)}-own-through;through|=reach
        # The importing file may use another name.
        stem=re.escape(Path(k).stem)
        if any(re.match(r'\s*(?:export\s+default\b|module\.exports\s*=)',l) for l in lines):
            for file,other in texts.items():
                found={x for l in other for pair in re.findall(r'\bimport\s+(\w+)[^\n]*[\'"/]'+stem+r'(?:\.\w+)?[\'"]|\b(\w+)\s*=\s*require\([^)]*[\'"/]'+stem+r'(?:\.\w+)?[\'"]',l) for x in pair if x}
                if found:own|=found;importers.add(file)
        names|=own
    if names|through:
        rx=re.compile(r'\b(?:'+'|'.join(map(re.escape,sorted(names|through)))+r')\s+as\s+(\w+)')
        for other in texts.values():names.update(x for l in other if ' as ' in l for x in rx.findall(l))
    return names,through,classes-names,importers-changes
def users(names,texts,paths):
    """Those files that use one of the names. A page of text only counts when it writes the name as code."""
    if not names:return set()
    code=re.compile(word(names));prose=re.compile(r'`[^`\n]*(?:'+word(names)+r')[^`\n]*`')
    return {k for k in paths if k in texts and (prose if PROSE.search(k) else code).search('\n'.join(texts[k]))}
def linked(ev,texts,changes,related):
    """The related files that use what changed, and files that use it without an import that the index can follow."""
    names,through,classes,importers=changed_names(ev,texts,changes)
    using=users(names|through,texts,related|importers) or users(classes,texts,related)
    for n in names:
        if len(n)>3 and n.lower() not in COMMON:
            far=users({n},texts,[k for k in texts if k not in changes|related and not PROSE.search(k)])
            if len(far)<=8:using|=far          # in more files it is a word, not a link
    return using or set(sorted(related,key=lambda k:(bool(PROSE.search(k)),'test' not in k.lower(),len(texts.get(k,())),k))[:3])

def packet(ev,m,texts,nodes,deps,invalid,task,target,critical=False,previous=None,prior_hashes=None,planner=None,change=False):
    """Prioritize contracts, assertions and changed lines, including a second local caller traversal."""
    changes={k for k,v in m['files'].items() if v['state'] and v['state']!=['file']}
    if previous is not None:changes={k for k,v in m['files'].items() if v!=previous.get(k)}
    related={k for k,v in deps.items() if changes&v}|{d for k in changes for d in deps.get(k,())}
    narrow_to=None;unused=[]
    if change and previous is None and not critical and changes and any(b.get('changes') for b in ev['excerpts']):
        # A review of a change is about the change. A file that imports the changed one without using what changed only costs tokens and attention.
        every=related&set(texts);related=linked(ev,texts,changes,related)
        narrow_to=changes|related;unused=sorted(every-narrow_to)
    priority=changes|related
    if critical:priority|={k for k,v in deps.items() if v&related}
    priority&=set(texts)
    terms=set(re.findall(r'\b\w{4,}\b',task.lower()))-set('review this project both other have read changes independently debate'.split())
    mandatory=[];extra=[];lines={};seen=set();core={}
    blocks=[b for b in ev['excerpts'] if narrow_to is None or b['path'] in narrow_to]
    for k in sorted(priority-set(m['ranges'])):
        blocks.append(dict(path=k,lines=[f'{i} {l}' for i,l in enumerate(texts[k],1)]))
    for block in blocks:
        k=block['path'];required=set(nodes[k]['markers']);before=set()
        if k in priority or 'test' in k.lower():required.update(nodes[k]['defs'].values())
        if k in changes:
            before,required=required,set()
            if previous is not None and k in previous and previous[k]!=m['files'][k]:
                old_hashes=(prior_hashes or {}).get(k,[])
                required.update(i for i in range(1,len(texts[k])+1) if i>len(old_hashes) or digest(texts[k][i-1])[:16]!=old_hashes[i-1])
            elif block.get('changes'):
                for at,num in re.findall(r'@@ .*?\+(\d+)(?:,(\d+))? @@',block['changes']):required.update(range(int(at),int(at)+int(num or 1)))
            elif 'untracked' in m['files'][k]['state']:required.update(range(1,len(texts[k])+1))
            core.setdefault(k,set()).update(required);required|=before|core[k]          # the change is listed once, with the first lines of a file, and counts for all of them
        if k in priority and len(texts[k])<45:required.update(range(1,len(texts[k])+1))
        focus=set()
        for i,line in enumerate(texts[k],1):
            if i in required or any(t in line.lower() for t in terms):focus.update(range(max(1,i-3),min(len(texts[k]),i+3)+1))
        if len(texts[k])<35 and previous is None:focus.update(range(1,len(texts[k])+1))
        if previous is not None and k not in priority and not required:continue
        if not focus:focus.update(range(1,7))
        selected=[l for l in block['lines'] if int(l.split(' ',1)[0]) in focus]
        for l in selected:seen.add((k,int(l.split(' ',1)[0])))
        if selected or block.get('changes'):
            (mandatory if required or k in priority else extra).append(block|dict(lines=selected))
    limit=max(800,target*3-3100);left=[]
    if len(pack(mandatory).encode())>limit:mandatory,left=tighten(mandatory,core,nodes,texts,limit)
    chosen=list(mandatory);size=len(pack(chosen).encode());shared=[]
    if planner and extra:
        # An experiment may only put allowed optional evidence in another order. It works on copies. The
        # originals are used in the order it returned, and only if that is exactly the same evidence.
        names={b['path'] for b in extra};own={}
        for b in extra:own.setdefault(pack(b),[]).append(b)
        order,shared=map(list,planner(task,copy.deepcopy(extra),copy.deepcopy(dict(nodes=nodes,deps=deps,texts=texts,used=size,room=limit-size))))
        order=[pack(b) for b in order]
        if sorted(order)!=sorted(map(pack,extra)) or not set(shared)<=names:raise Refused('planner changed the evidence set')
        extra=[own[k].pop(0) for k in order]
    for b in extra:
        w=len(pack(b).encode())
        if size+w<=limit:chosen.append(b);size+=w
    if not chosen:chosen=blocks[:1]
    if previous is None and len(pack(blocks).encode())<limit and len(pack(blocks))<2*len(pack(chosen)):chosen=blocks
    ranges={}
    for b in chosen:
        arr=ranges.setdefault(b['path'],[])
        for line in b['lines']:
            i=int(line.split(' ',1)[0])
            if arr and arr[-1][1]+1==i:arr[-1][1]=i
            else:arr.append([i,i])
    m['ranges']=ranges
    m['selection']=dict(related=sorted(related)[:40],target=target,focused_bytes=len(pack(chosen).encode()),original_bytes=len(pack(ev).encode()),omitted_blocks=len(blocks)-len(chosen),**({'left_out':left} if left else {}),**({'unused':unused} if unused else {}),**({'shared':sorted(shared)} if shared else {}))
    if chosen==ev['excerpts']:return ev
    return dict(excerpts=chosen,inventory=ev['inventory'],plan='contracts/tests/callers')

def fact_key(m,p,choice,task,policy,packet,auth):
    return digest(pack([m['project'],auth,p,choice['model'],choice['version'],choice['effort'],task,policy,'reader-v2',digest(pack(packet))]))

def facts(store,m,texts,key,rows=None,deps=None):
    with store.db() as db:
        if rows is None:
            r=db.execute('SELECT refs FROM facts WHERE project=? AND key=?',(m['project'],key)).fetchone()
            if not r:return
            obj=json.loads(r[0])
            if any(k not in m['files'] or m['files'][k]['sha256']!=v['sha'] for k,v in obj.items()):return
            rows=[x for v in obj.values() for x in v['locations']]
        else:
            paths={a['path'] for a in rows}
            paths|={d for k in paths for d in deps.get(k,()) if d in m['files']}
            obj={k:dict(sha=m['files'][k]['sha256'],locations=[a for a in rows if a['path']==k]) for k in paths}
            db.execute('INSERT OR REPLACE INTO facts VALUES(?,?,?,?)',(m['project'],key,pack(obj),time.time()))
    return [a for a in rows if a['path'] in texts and 1<=a['line']<=len(texts[a['path']])]

def verification(before,after):
    return {(False,True):'supported correction',(True,True):'not reproduced',(False,False):'unverified correction',(True,False):'regression'}[before,after]

def counterfactuals(texts,ranges,checks):
    """No execution. Compare isolated AST copies against the same independent literal assertions."""
    result=[]
    for d in checks:
        if not isinstance(d,dict) or d['passed']:continue
        k=d['source'];tree=ast.parse('\n'.join(texts[k]))
        expr=tree.body[0].body[0].value
        flip={ast.LtE:ast.Lt,ast.Lt:ast.LtE,ast.GtE:ast.Gt,ast.Gt:ast.GtE}
        if type(expr.ops[0]) not in flip:continue
        expr.ops[0]=flip[type(expr.ops[0])]()
        revised=constants_checks(texts|{k:ast.unparse(tree).splitlines()},ranges)
        peers=[a for a in revised if a['source']==k]
        case=next((a for a in peers if a['test']==d['test'] and a['assertion']==d['assertion']),None)
        if case:result.append(dict(source=k,line=d['line'],test=d['test'],assertion=d['assertion'],trigger=d['argument'],
              verdict=verification(False,case['passed']),adjacent_pass=all(x['passed'] for x in peers),method='isolated static comparison, no project execution'))
    return result

def narrow(packet,nodes,priority,facts=()):
    """Keep original changed lines, tests and contracts. A reader can select additional context only."""
    highlights={}
    for row in facts:highlights.setdefault(row['path'],set()).add(row['line'])
    blocks=[]
    for b in packet['excerpts']:
        k=b['path']
        if k in priority or b.get('changes') or 'test' in k.casefold() or k.lower().endswith(('.proto','.sql','.yaml','.toml','.json')):
            blocks.append(b);continue
        anchors=highlights.get(k,set())|set(nodes[k]['markers'])|set(nodes[k]['defs'].values())
        keep={n+i for n in anchors for i in range(-2,3)}
        lines=[l for l in b['lines'] if int(l.split(' ',1)[0]) in keep]
        if lines:blocks.append(b|dict(lines=lines))
    return packet|dict(excerpts=blocks)

def covered(packet):
    ranges={}
    for b in packet['excerpts']:
        arr=ranges.setdefault(b['path'],[])
        for line in b['lines']:
            i=int(line.split(' ',1)[0])
            if arr and arr[-1][1]+1==i:arr[-1][1]=i
            else:arr.append([i,i])
    return ranges

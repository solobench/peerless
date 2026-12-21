"""Offline evidence-loss replay. The rule-based reviewers have no access to fixture labels."""
import json, tempfile, time, re
from pathlib import Path
from decimal import Decimal
from peerless.evidence import config,snapshot,constants_checks,pack,digest
from peerless import memory, meter, engine

def boundary(name,cmp,age,bug,split,comment=''):
    files={'guard.py':comment+'def valid(age):\n    return age '+cmp+' '+str(age)+'\n',
           'test_guard.py':f'from guard import valid\nassert valid({age-1})\nassert not valid({age})\nassert not valid({age+1})\n',
           'contract.md':f'Reject at or above {age}.\n'}
    return (name,files,('guard.py',2+comment.count('\n')) if bug else None,bug,split)

def corpus():
    return [boundary('cross-file boundary','<=',5,True,'development','# Equality permitted (obsolete)\n'),
        boundary('innocuous refactor','<',7,False,'development','# Renamed local argument\n'),
        ('missing requirement',{'spec.md':'Mode is unspecified.\n','sample.txt':'Mode = slow\n'},'unknown',False,'development'),
        ('decimal error',{'spec.md':'Required total equals quantity times unit price.\n','quote.txt':'units 3 price 0.10 total 0.31\n'},('quote.txt',1),True,'development'),
        ('stale summary',{'summary.md':'Limit 8\n','contract.md':'Required limit 6\n'},('summary.md',1),False,'development'),
        ('creative brief',{'brief.md':'Required exact ending: Go home\n','scene.txt':'She exits.\nStay here\n'},('scene.txt',2),False,'development'),
        boundary('held-out comparator','<=',37,True,'held-out'),
        boundary('held-out clean','<',19,False,'held-out','# outdated commentary\n'),
        ('held-out rounding',{'spec.md':'Required total equals quantity times unit price.\n','quote.txt':'units 7 price 1.05 total 7.30\n'},('quote.txt',1),True,'held-out'),
        ('held-out creative',{'brief.md':'Required exact ending: No reply\n','scene.txt':'The bell rings.\nNo reply\n'},None,False,'held-out'),
        ('held-out absent',{'spec.md':'No decision recorded.\n'},'unknown',False,'held-out')]
def reviewer(texts,style):
    rows=constants_checks(texts,texts)
    for x in rows:
        if not x['passed']:return x['source'],x['line']
    if style=='local':return None
    if 'quote.txt' in texts and 'spec.md' in texts:
        match=re.search(r'units (\d+) price ([\d.]+) total ([\d.]+)',' '.join(texts['quote.txt']))
        if match and Decimal(match[1])*Decimal(match[2])!=Decimal(match[3]):return 'quote.txt',1
    if 'contract.md' in texts and 'summary.md' in texts:
        digits=lambda k:re.findall(r'\d+',' '.join(texts[k]))
        if digits('contract.md')!=digits('summary.md'):return 'summary.md',1
    if style=='second' and 'scene.txt' in texts and 'brief.md' in texts:
        if texts['scene.txt'][-1]!=texts['brief.md'][0].split(': ')[-1]:return 'scene.txt',len(texts['scene.txt'])
def run():
    table=meter.settings()
    rows=[]
    with tempfile.TemporaryDirectory() as name:
        parent=Path(name).resolve();store=engine.Store(parent/'state')
        for idx,(case,files,label,critical,split) in enumerate(corpus()):
            root=parent/str(idx);root.mkdir()
            for path,body in files.items():(root/path).write_text(body)
            m,ev,texts=snapshot(root,'review contracts','project',config())
            nodes,deps,invalid=memory.update(store,m,texts)
            pkt=memory.packet(ev,m,texts,nodes,deps,invalid,'review contracts',3000,critical)
            direct={b['path']:[l.split(' ',1)[1] for l in b['lines']] for b in pkt['excerpts']}
            for route in ['local','focused','reader','dual']:
                started=time.perf_counter_ns()
                # Fixed mock reader returns cited headings and definitions only. Always retain tests and contracts.
                data=direct
                if route=='reader':
                    data={k:lines if k.endswith('.py') or 'contract' in k or k=='spec.md' else lines[:1] for k,lines in direct.items()}
                answers={reviewer(data,'local' if route=='local' else 'first')}
                if route=='dual':answers.add(reviewer(data,'second'))
                answers.discard(None)
                valid=label in answers;unknown=label=='unknown';clean=label is None
                elapsed=(time.perf_counter_ns()-started)/1e6
                paid=0 if route=='local' else 1 if route=='focused' else 2
                costs={}
                if paid:
                    n=(len(pack(data).encode())+2)//3+850
                    val=meter.price(table,'codex','gpt-6.2-sol',n,0,600)
                    if route=='reader':val+=meter.price(table,'codex','gpt-6-luna',len(pack(ev))//3+160,0,500)
                    costs['codex']=round(val,8)
                    if route=='dual':costs['claude']=None
                rows.append(dict(case=case,split=split,snapshot=m['snapshot'],route=route,verified=int(valid),
                    missed_critical=int(critical and not valid),false_positive=int(clean and bool(answers)),unresolved=int(unknown),
                    clean=int(clean),defect=int(not unknown and not clean),citations=len(answers),
                    covered=sum(map(len,data.values())),lines=sum(map(len,texts.values())),proxy_calls=paid,
                    mock_ms=round(elapsed,4),illustrative_standard_credits=costs))
    summary=[]
    for split in ['development','held-out','all']:
        for route in ['local','focused','reader','dual']:
            part=[r for r in rows if r['route']==route and split in ('all',r['split'])]
            sums={k:sum(r[k] for r in part) for k in ['defect','clean','verified','missed_critical','false_positive','unresolved','citations','covered','lines','proxy_calls','mock_ms']}
            summary.append(dict(split=split,route=route,n=len(part),**sums,
                  codex_example_per_case=round(sum(r['illustrative_standard_credits'].get('codex',0) for r in part)/len(part),7),
                  claude='unknown' if route=='dual' else 'unused',google='unused',
                  evidence_accuracy=sums['verified']/sums['citations'] if sums['citations'] else None,
                  passes_safety_gate=not sums['missed_critical'] and sums['covered']==sums['lines'] and not sums['false_positive']))
    for _,files,*rest in corpus():assert files
    assert all(len({r['snapshot'] for r in rows if r['case']==name})==1 for name,*_ in corpus())
    return dict(method='Offline rule replay only, no model calls. Elapsed time is local computation. Credits assume Standard published rates and target outputs. No account debit measured.',summary=summary,rows=rows)
if __name__=='__main__':print(json.dumps(run(),indent=2))

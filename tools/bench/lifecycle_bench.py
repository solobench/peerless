"""Offline comparisons. Measure byte counts separately from local latency and real CLI usage."""
import json, random, statistics, tempfile, time
from pathlib import Path
from unittest.mock import patch
from peerless.engine import Store
from peerless.evidence import identity, pack
from peerless import lifecycle as life, registry
from test_adaptive import catalog
from test_lifecycle import marker, Mock, image

def timed(fn):
    start=time.perf_counter_ns();result=fn()
    return result,(time.perf_counter_ns()-start)/1e6

def bench():
    def median(seq):return round(statistics.median(seq),3)
    with tempfile.TemporaryDirectory() as d,patch.object(registry,'read',return_value=catalog()):
        parent=Path(d).resolve()
        roots=[parent/marker() for _ in range(20)]
        store=Store(parent/'state')
        def op(r,a='open',**kw):return life.operate(store,r,'codex',a,**kw)
        old={};new={};times=[];prior=[];resumes=[];status=[];hits=stable=survived=0
        for r in roots:
            r.mkdir()
            old[r],ms=timed(lambda:identity(r));prior.append(ms)
            data,ms=timed(lambda:op(r));times.append(ms)
            word=marker()
            new[r]=data['conversations'],word
            op(r,'checkpoint',task=word,kind='decision')
        random.shuffle(roots)
        store=Store(store.state)
        for r in roots:
            data,ms=timed(lambda:op(r,'recover'));resumes.append(ms)
            hits+=data['conversations']==new[r][0] and [x['note'] for x in data['memory']]==[new[r][1]]
            _,ms=timed(lambda:op(r,'status'));status.append(ms)
            renamed=r.rename(parent/marker())
            stable+=old[r]==identity(renamed)
            survived+=op(renamed)['conversations']==new[r][0]
        r=parent/marker();r.mkdir()
        for i in range(32):op(r,'checkpoint',task='item '+str(i)+' '+('sample note '*22),kind='component')
        op(r,'checkpoint',task='exact scope match',kind='decision')
        for i in range(10):op(r,'checkpoint',task='later '+marker(),kind='component')
        selected=op(r,'status',task='exact scope')['memory']
        with store.db() as db:all_notes=[row[0] for row in db.execute('SELECT body FROM memory_records WHERE project=?',(op_id(db,r),))]
        adapter=Mock('claude')
        f=r/'part.txt';f.write_text('item 17\n'*300)
        run=lambda:op(r,'turn',provider='claude',task='Describe the specified component',paths=[f.name],adapter=adapter)
        run();run()
        f.write_text('item 18\n'*300)
        run()
        png=r/'part.png';png.write_bytes(image(1))
        a=op(r,'visual',paths=[png.name]);png.write_bytes(image(2))
        b=op(r,'visual',paths=[png.name])
        return dict(projects=20,baseline='v1.2 evidence.identity function, no persistence',v12_identity_ms=median(prior),
            v4_open_ms=median(times),v4_recover_ms=median(resumes),v4_status_ms=median(status),matched_reopens=hits,
            rename_v12=stable,rename_v4=survived,all_notes_bytes=len(pack(all_notes).encode()),
            selected_notes_bytes=len(pack([i['note'] for i in selected]).encode()),match_present='exact scope match' in pack(selected),
            application_prompt_bytes=[len(msg.encode()) for msg in adapter.calls],edited_text_present='item 18' in adapter.calls[-1],
            visual_changed_tiles=[a['changed_count'],b['changed_count']],network_calls=0)

def op_id(db,r):return life.resolve_project(db,r)[1]['id']
if __name__=='__main__':print(json.dumps(bench(),indent=2))

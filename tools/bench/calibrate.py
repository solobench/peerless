"""Local, paired ablations. Never launches a model. Keep coverage and quality constraints explicit."""
import json, tempfile, time, statistics
from pathlib import Path
import benchmark as benchmark;from peerless import memory, brief, planner, engine, peers, meter
from peerless.evidence import config,pack,snapshot,constants_checks
def replay():
    def measure(fn,runs=5):
        start=time.perf_counter_ns()
        for _ in range(runs):result=fn()
        return (time.perf_counter_ns()-start)/1e6/runs,result
    result=benchmark.run()
    rows=[]
    for name,files,truth,critical,split in benchmark.corpus():
        with tempfile.TemporaryDirectory() as t:
            parent=Path(t).resolve();root=parent/'project';root.mkdir()
            for k,v in files.items():(root/k).write_text(v)
            store=engine.Store(parent/'db')
            task='Ask both to review the original contract independently'
            c=config();m,ev,lines=snapshot(root,task,'project',c)
            route=planner.classify(task,'codex')
            begin=time.perf_counter_ns()
            nodes,deps,invalid=memory.update(store,m,lines)
            cold=(time.perf_counter_ns()-begin)/1e6
            warm,nxt=measure(lambda:memory.update(store,m,lines))
            assert nxt[0]==nodes and not nxt[2]
            pkt=memory.packet(ev,m,lines,nodes,deps,invalid,task,4000,critical)
            compiled=brief.compile_packet(task,route,m,pkt,'codex',route['peers'])
            request=brief.planning_input(task,route,compiled)
            # Construct a valid model-free proposal. Neither truth labels nor other reviewers are inputs.
            response=pack(dict(checks=[dict(goal=goal,focus='evidence',extra=[]) for goal in request['goals']]))
            parsed=brief.proposal(response,request['goals'],request['catalog'])
            planned=brief.compile_packet(task,route,m,pkt,'codex',route['peers'],parsed)
            def size(plan):
                values=[]
                for p in route['peers']:
                    payload=dict(task=task,nonce='0123456789abcdef',**brief.deliver(plan,p,pkt))
                    values.append(len(peers.prompt(payload,1,c|dict(reply_tokens=800)).encode()))
                return sum(values)
            direct=size(compiled)
            planning=len((brief.INSTRUCTION+pack(request)+response).encode())
            full=size(planned)+planning
            assert compiled['briefs']==planned['briefs']
            rows.append(dict(case=name,split=split,snapshot=m['snapshot'],same_evidence=True,host='codex',
                direct_bytes=direct,assisted_bytes=full,helper_bytes=planning,planner_enabled=full<direct,
                cold_index_ms=round(cold,4),warm_index_ms=round(warm,4),cold_parsed=len(nodes),warm_parsed=m['memory']['reparsed'],
                original_bytes=len(pack(ev).encode()),focused_bytes=len(pack(pkt).encode())))
    held=[r for r in rows if r['split']=='held-out']
    result['planner_replay']=rows
    result['paired']={k:sum(r[k] for r in held) for k in ('direct_bytes','assisted_bytes','helper_bytes','cold_parsed','warm_parsed','original_bytes','focused_bytes')}
    result['paired'].update(n=len(held),scope='held-out, same host, requests and coverage',planner_default=False)
    result['ablation_notes']={'planner':'Same evidence. Adds one helper and more serialized bytes. Off.',
      'reader_before_review':'Loses two original lines in this replay and adds a call. Off. Explicit semantic extraction remains available.',
      'router':'One deterministic local classification versus an additional classifier call. No model calls or tokens for classification.',
      'index':'Warm parse counts and local timings measured. No claim of cloud savings or faster wall time on small files.',
      'cache':'Revalidate citations and dependencies on each hit. Never reuse independent verdicts.',
      'debate':'A settled pair stops after two opinions unless the request requires a challenge. Three-round and forced-debate controls in tests.',
      'plugins':'No clone of third-party helpers or idle pings. Their savings outside this bridge are unmeasured.'}
    return result
if __name__=='__main__':print(json.dumps(replay(),indent=2))

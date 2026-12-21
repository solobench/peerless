"""Explicit, metered CLI routing acceptance using only self-created fixtures."""
import tempfile, sys, uuid, os, subprocess as sp, time, json, re, signal
from pathlib import Path as P
from peerless import fixtures, engine, peers, routing, registry, install, compatibility
from peerless.evidence import *
from peerless.install import TOOLS
def host(p,root,label,suffix='',natural=False):
    tmp=root.parent
    env=peers.environment(tmp);env.pop('PEERLESS_CHILD')
    env['PATH']=str(HOME/'.local/bin')+':/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin'
    msg=f"""Get the other two to review this project independently and debate the boundary bug. The requirement is that an age of exactly five seconds must be rejected. I suspect quote.py line 3 accepts equality. Leave the project unchanged. Use DEEP mode and project scope. Use the whole synthetic project at {root} as the active root. No commands, file changes, unrelated tools, or other providers. Use the installed review integration, never alternative methods. Wait for the combined result in this chat, then briefly report the job ID, peer names, finding, checks and debate. If blocked, state why and stop. Run tag {label}."""+suffix
    if iteration_mode:=('STANDARD' if '-2-' in label else ''):
        msg=msg.replace('DEEP mode','STANDARD mode for a bounded code review').replace('debate the boundary bug','debate the boundary bug once')
    if natural:
        msg="Get the other two to review this project independently. Have all three of you debate the important disagreements, verify the strongest claims and tell me what needs fixing. Leave the project unchanged."
    if not install.registered(HOME,p):raise Refused('missing installed tool')
    mode='standard' if iteration_mode else 'deep'
    plan=routing.plan(mode,registry.read(providers=[p]),[p],task=msg,tier='bounded' if mode=='standard' else 'complex')[p]
    if plan.get('blocked'):return {'error':plan['blocked']}
    if plan['fallback']:print('Explicit fallback',pack(plan['fallback']),flush=True)
    model,level=plan['model'],plan['effort']
    c=config()|dict(mode=mode,tier=plan['tier'],policy_task=msg,phase='independent',policy=routing.settings(),
                    models={p:model},efforts={p:level},limit=plan['target_effort'])
    auth=peers.login(p,env,tmp)
    if auth.startswith('blocked'):return {'error':auth}
    if p=='codex':
        args=['exec','--ephemeral','--skip-git-repo-check','-s','read-only','--json','-m',model,'-c','model_reasoning_effort='+json.dumps(level),
              '-c','mcp_servers.agentmesh.enabled=false','-c','mcp_servers.node_repl.enabled=false','--disable','apps','--disable','plugins','--disable','multi_agent','-']
    elif p=='claude':
        env['CLAUDE_CODE_EFFORT_LEVEL']=level
        args=['-p','--verbose','--output-format','stream-json','--no-session-persistence','--model',model,'--effort',level,
              '--settings',pack(dict(maxEffortLevel=level,effortLevel=level,enabledPlugins={k+'@token-saving-mods':False for k in compatibility.PACK})),'--strict-mcp-config','--mcp-config',
              pack({'mcpServers':{'peerless':install.entry(HOME,p)}}),'--permission-mode','dontAsk','--tools','','--allowedTools',','.join('mcp__peerless__'+k for k in TOOLS)]
    else:
        allow=['mcp(peerless/'+k+')' for k in TOOLS]
        args=['--model',model,'--effort',level,'--settings',pack({'permissions':{'allow':allow,'deny':['command(*)','write_file(*)','read_url(*)']}}),'--print-timeout','360s','--output-format','stream-json','--input-format','stream-json','-p','']
        msg=pack(dict(event='user',message=dict(content=msg)))+'\n'
    receipt=dict(provider=p,requested_model=model,requested_effort=level,dispatched_model=model,dispatched_effort=level,
                 actual_model='unverified',session_model='unverified',effective_effort='unverified',session_effort='unverified',usage={})
    peers.validate_dispatch(p,c)
    start=time.monotonic()
    proc=sp.Popen([peers.binary(p),*args],cwd=root if natural else tmp,env=env,stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.PIPE,start_new_session=True)
    receipt['pid']=proc.pid
    try:out,err=proc.communicate(msg.encode(),timeout=420)
    except sp.TimeoutExpired:
        peers.terminate(proc);return receipt|{'error':'host timeout'}
    j=[json.loads(x) for x in out.decode().splitlines() if x.startswith('{')]
    peers.metadata(p,j,receipt)
    receipt['seconds']=round(time.monotonic()-start,2)
    if p=='codex':
        messages=[a['item']['text'] for a in j if a.get('type')=='item.completed' and a['item'].get('type')=='agent_message']
        answer=messages[-1] if messages else 'no answer'
        tools=[a['item'].get('tool') for a in j if a.get('type')=='item.completed' and a['item'].get('type')=='mcp_tool_call']
    elif p=='claude':
        answer=j[-1].get('result','') if j else ''
        tools=[x['name'] for a in j if a.get('type')=='assistant' for x in a['message']['content'] if x.get('type')=='tool_use']
    else:
        answer=next((a['result'].get('response','') for a in j if a.get('event')=='result'),'')
        tools=[a['step_update'].get('state') for a in j if a.get('step_update',{}).get('step_type')=='tool']
    return receipt|dict(rc=proc.returncode,answer=clean(answer.replace(str(root),'<fixture>'),1600),ids=re.findall(r'\b[0-9a-f]{32}\b',answer),tools=tools,
                        error=peers.classify(err.decode(errors='replace')) if proc.returncode else None)
def test(p,iteration,natural=False):
    label=p+'-'+str(iteration)+'-'+uuid.uuid4().hex[:6]
    with tempfile.TemporaryDirectory(prefix='Peerless-') as td:
        t=P(td).resolve()
        root=fixtures.seed(t/('Alpha space Ω' if iteration==1 else 'Bravo différent'),iteration==1)
        before=snapshot(root,'','project',config())[0]
        s=engine.Store()
        print('starting',label,flush=True)
        host_result=host(p,root,label,natural=natural)
        jobs=s.history(root,p,'export')
        if jobs:
            j=jobs[0]
            while s.view(root,p,j['job'],wait=15)['state'] not in engine.FINAL:pass
            j=s.view(root,p,j['job'],'detail')
            result={k:j.get(k) for k in ('job','state','snapshot','events','checks','missing','calls','reason','assessment','mode','selection','notices','usage','duration_seconds','stop_reason','recommendation','peer_positions','decisions','coverage')}
            result['rounds']=[list(a) for a in j['rounds']]
            result['combined_id_in_host']=j['job'] in host_result.get('ids',[])
        else:result={'state':'no job'}
        result.update(label=label,host=host_result,unchanged=not engine.delta(before,snapshot(root,'','project',config())[0]))
        print(pack(result),flush=True)
        if host_result.get('identity_conflict') or any(a.get('identity_conflict') for a in result.get('calls',[])):raise Refused('runtime conflict, stop acceptance')
if __name__=='__main__':
    for target in sys.argv[1:]:
        test(target[:-1],int(target[-1]))

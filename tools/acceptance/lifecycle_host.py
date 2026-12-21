"""Observe real SessionStart delivery with closed input and no generated prompt."""
import json, os, subprocess as sp, tempfile
from pathlib import Path
from peerless import peers, native, lifecycle, registry, routing
from peerless.evidence import config, pack
from peerless.engine import Store

def startup(p):
    with tempfile.TemporaryDirectory() as name:
        base=Path(name).resolve()
        root=base/lifecycle.uid();root.mkdir()
        env=peers.environment(base);env.pop('PEERLESS_CHILD')
        task='Check session initialization'
        item=routing.plan('standard',registry.read(providers=[p]),[p],task=task,tier='bounded')[p]
        c=config()|dict(policy_task=task,mode='standard',tier='bounded',phase='independent',models={p:item['model']},efforts={p:item['effort']})
        peers.validate_dispatch(p,c)
        args=[peers.binary(p),'--model',item['model'],'--effort',item['effort'],'--input-format','stream-json','--output-format','stream-json','--disable-slash-commands','-p']
        if p=='claude':
            args+=['--verbose','--strict-mcp-config','--tools','','--no-session-persistence','--include-hook-events','--permission-mode','dontAsk']
            data=pack(dict(type='control_request',request_id='setup',request=dict(subtype='initialize')))+'\n'
        else:
            args+=['','--log-file',str(base/'native.log'),'--settings',pack({'permissions':{'deny':[k+'(*)' for k in ['command','mcp','read_file','write_file','read_url']]}})]
            data=''
        store=Store()
        with native.process(args,root,env,22) as proc:
            try:
                out,err=proc.communicate(data.encode(),timeout=20)
                events=[json.loads(line) for line in out.splitlines() if line.startswith(b'{')]
                print(p,'exit',proc.returncode,'events',[(e.get('event') or e.get('type'),e.get('subtype')) for e in events][:10],
                      'stderr bytes',len(err))
            except sp.TimeoutExpired:print(p,'startup timeout')
        with store.db() as db:
            project=lifecycle.resolve_project(db,root)[1]
            print(p,'automatic registration',bool(project))
        if project:lifecycle.operate(store,root,p,'forget')

if __name__=='__main__':
    for p in ('claude','antigravity'):startup(p)

"""Check the actual installed fragments, fresh MCP processes, advertised roots and exact registrations."""
import asyncio, json, os, subprocess as sp, tempfile, uuid
from pathlib import Path
from mcp import ClientSession, StdioServerParameters, types
from mcp.client.stdio import stdio_client
from peerless.engine import Store
from peerless.evidence import BASE, HOME, PROVIDERS, pack
from peerless import lifecycle as life, install, native, peers

def check(value,message):
    if not value:raise RuntimeError(message)

def run_hook(store,root,p):
    cfg=json.loads((HOME/install.HOOKS[p]).read_text())
    hooks=cfg['peerless-lifecycle' if p=='antigravity' else 'hooks']
    sid=life.uid()
    for event in ('SessionStart','Stop'):
        import shlex
        commands=hooks[event] if p=='antigravity' else [item for group in hooks[event] for item in group['hooks']]
        args=[shlex.split(x['command']) for x in commands if x.get('type')=='command' and 'peerless hook' in x['command']]
        check(args==[[str(BASE/'bin/peerless'),'hook',p,event]],'unexpected hook registration')
        data=dict(conversationId=sid,workspacePaths=[str(root)],hookEventName=event) if p=='antigravity' else dict(cwd=str(root),session_id=sid,hook_event_name=event)
        done=sp.run(args[0],input=pack(data),text=True,cwd=root,capture_output=True,check=True,timeout=15)
        check(not done.stdout and not done.stderr,'unexpected hook output')
    with store.db() as db:
        row=life.resolve_project(db,root)[1]
        check(row and db.execute("SELECT 1 FROM operation_log WHERE project=? AND provider=? AND event='HOST_STOPPED'",(row['id'],p)).fetchone(),'missing hook')
        return row['id']

async def probe(store,root,p):
    async def roots(_):return types.ListRootsResult(roots=[types.Root(uri=root.as_uri())])
    entry=install.entry(HOME,p)
    client_args=StdioServerParameters(command=entry['command'],args=entry['args'],env={'HOME':str(HOME),'PATH':'/usr/bin:/bin'})
    async with stdio_client(client_args) as io,ClientSession(*io,list_roots_callback=roots) as client:
        await client.initialize()
        tools=await client.list_tools()
        check(set(t.name for t in tools.tools)==set(install.TOOLS),'tools mismatch')
        with store.db() as db:
            row=life.resolve_project(db,root)[1]
            check(row,'discovery failed to open workspace')
        result=await client.call_tool('project_lifecycle',dict(root=str(root),action='status'))
        check(not result.isError,'status failed')
        data=result.structuredContent or json.loads(result.content[0].text)
        check(data['inference_calls']==0 and len(data['conversations'])==3,'invalid open')
        bad=await client.call_tool('project_lifecycle',dict(root=str(root.parent),action='status'))
        check(bad.isError,'root guard failed')
        return row['id'],data['conversations']

async def smoke():
    store=Store()
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp).resolve()
        for p in PROVIDERS:
            check(install.registered(HOME,p),'missing registration')
            root=folder/uuid.uuid4().hex;root.mkdir()
            k=run_hook(store,root,p)
            life.operate(store,root,p,'forget')
            first=await probe(store,root,p)
            check(first[0]!=k,'stale identity')
            check(first==await probe(store,root,p),'restart mismatch')
            print(p,'hook replay, MCP discovery, local status, isolation and restart passed')
            life.operate(store,root,p,'forget')
        root=folder/uuid.uuid4().hex;root.mkdir()
        results=await asyncio.gather(*(probe(store,root,p) for p in PROVIDERS))
        check(results[0]==results[1]==results[2],'simultaneous MCP clients diverged')
        print('three concurrent MCP clients agreed')
        life.operate(store,root,'codex','forget')
        env=peers.environment(folder)
        env.pop('PEERLESS_CHILD')
        with native.process([peers.binary('codex'),'app-server','--listen','stdio://'],root,env,15) as proc:
            rpc=native.RPC(proc,15)
            response=rpc.call('hooks/list',dict(cwds=[str(root)]))
            for item in response['data']:
                print('codex hook metadata',[(x['eventName'],x['trustStatus']) for x in item['hooks']
                        if str(x.get('sourcePath'))==str(HOME/install.HOOKS['codex'])],len(item['errors']),'config errors')

if __name__=='__main__':asyncio.run(smoke())

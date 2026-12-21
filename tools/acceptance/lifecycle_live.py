"""Explicit, bounded, synthetic subscription tests. One initial turn and at most one exact resume per target."""
import argparse, json, tempfile, uuid
from pathlib import Path
from peerless.engine import Store
from peerless.evidence import PROVIDERS, digest, pack, Refused
from peerless import lifecycle as life

def probe(p):
    with tempfile.TemporaryDirectory() as name:
        root=Path(name).resolve()/uuid.uuid4().hex[:14];root.mkdir()
        others=[a for a in PROVIDERS if a!=p]
        code=lambda:'R'+uuid.uuid4().hex[:9]
        first=code()
        def invoke(task):
            result=life.operate(Store(),root,others[0],'turn',provider=p,task=task,request=life.uid())
            receipt=result['receipt'].copy()
            sid=receipt.pop('native',None)
            receipt['id_digest']=digest(sid)[:16] if sid else None
            print(pack(receipt),flush=True)
            return result['answer'] or '',sid
        try:
            answer,sid=invoke('Remember the exact string '+first+' for the next turn. Reply only with that string.')
            ok=first in answer
            print(pack(dict(provider=p,first=ok)),flush=True)
            if not ok or not sid:return False
            values=[]
            for author in others:
                value=code();values.append(value)
                life.operate(Store(),root,author,'handoff',provider=p,task='Relay string '+value)
            answer,sid2=invoke('Recall the string I asked you to remember in the previous turn. Reply with it followed by both new relay strings from the notes, space separated. No other words.')
            result=dict(same_id=sid==sid2,recall=first in answer,**{k+'_to_'+p:v in answer for k,v in zip(others,values)})
            print(pack(result),flush=True)
            return all(result.values())
        finally:
            cleanup=life.operate(Store(),root,others[0],'forget')
            print(pack(dict(cleanup=cleanup['local_cleanup_pending'])),flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('providers',nargs='+',choices=PROVIDERS)
    parser.add_argument('--live',action='store_true',required=True)
    args=parser.parse_args()
    outcomes=[]
    for p in dict.fromkeys(args.providers):
        try:outcomes.append(probe(p))
        except Exception as exc:
            import traceback
            traceback.print_exc();outcomes.append(False)
    raise SystemExit(0 if all(outcomes) else 1)

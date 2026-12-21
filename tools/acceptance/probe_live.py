"""Small, explicitly metered acceptance cases. Always use normal job budgets and generated inputs."""
from peerless.fixtures import P,seed,pack,tempfile,PROVIDERS
from peerless import engine
def test(p):
    with tempfile.TemporaryDirectory() as td:
        root=seed(P(td)/'brief',False)
        s=engine.Store()
        q='Summarize the discrepancy between the requirement, obsolete comment and acceptance test. Extract the decisive source locations.'
        caller=p;opts={}
        if p=='proof':
            q='Prove that the sample mean is an unbiased estimator of a common mean for dependent observations with finite first moments. Cross-check n=1 and n=2.'
            caller='codex'
        j=s.start(root,caller,q,'Check the stated assumptions against the original evidence.',scope='project',**opts)
        while s.view(root,caller,j['job'],wait=15)['state'] not in engine.FINAL:pass
        result=s.view(root,caller,j['job'],'detail')
        print(pack(dict(label=p,**{k:result.get(k) for k in ['job','state','selection','missing','reason','usage','calls','extraction','peer_positions','notices','snapshot','duration_seconds','stop_reason']})),flush=True)
        if any(a.get('identity_conflict') for a in result['calls']):raise RuntimeError('provider mismatch')
if __name__=='__main__':
    import sys
    for p in sys.argv[1:]:
        if p not in (*PROVIDERS,'proof'):raise ValueError('unknown probe')
        test(p)

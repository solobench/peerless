"""Synthetic data only. Never imported by the installed service."""
import tempfile, subprocess, time
from pathlib import Path as P
from .evidence import *
TASK='Reject quote ages at or above five seconds. Independently check this boundary and debate. No edits.'
def seed(root,gitrepo=True,bug=True):
    root.mkdir(parents=True,exist_ok=True)
    (root/'quote.py').write_text('# Exactly five is fine (obsolete).\ndef accept(age):\n    return age '+('<=' if bug else '<')+' 5\n')
    (root/'test_quote.py').write_text('from quote import accept\nassert accept(4.99)\nassert not accept(5)\nassert not accept(5.01)\n')
    if gitrepo:
        def g(*a):
            subprocess.run(['/usr/bin/git','-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false','-c','user.name=Test','-c','user.email=test@example.invalid',*a],cwd=root,check=True,capture_output=True,env={'PATH':'/usr/bin:/bin','GIT_CONFIG_GLOBAL':'/dev/null','GIT_CONFIG_NOSYSTEM':'1'})
        g('init','-q');g('add','quote.py','test_quote.py');g('commit','-qm','fixture')
        (root/'note.md').write_text('Reject at five.\n')
        g('add','note.md');(root/'note.md').write_text('Reject at five seconds.\n')
    (root/'README.md').write_text('An age of exactly five seconds MUST be rejected.\n')
    return root.resolve()
def fake(p,payload,phase,c,stop,state,started):
    f=dict(path='quote.py',line=3,severity='high',kind='source',issue='Accepts equality',evidence='inclusive comparison',impact='stale quote',fix='strict inequality',test='age 5')
    wrong=p=='claude' and phase==1
    if wrong:f['issue']='equality allowed by comment'
    reply=dict(nonce=payload['nonce'],verdict='reviewed',findings=[f] if '<=' in pack([x.get('lines') for x in payload['evidence']['excerpts']]) else [],assumptions='integer comparison',counterexample='float',falsifier='test exact boundary',uncertainty='none',stance='initial' if phase==1 else 'revise',requests=[dict(path='test_quote.py',line=3)] if phase==1 else [])
    return dict(provider=p,nonce=payload['nonce'],round=phase,status='ok',model='FAKE'),reply

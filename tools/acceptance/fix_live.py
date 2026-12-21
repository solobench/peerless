"""Coordinator-only synthetic fix demonstration. Never accepts project paths."""
import subprocess as sp, tempfile, sys, time, os, json, shutil;from peerless import fixtures, engine, peers
from peerless.evidence import *
def check(root):
    # Only use this with the two exact files we generated ourselves.
    with tempfile.TemporaryDirectory() as td:
        d=P(td).resolve()
        for rel in ('test_quote.py','quote.py'):shutil.copyfile(root/rel,d/rel)
        exe=P('/usr/bin/python3')
        policy=f'''(version 1)(allow default)
(deny network* file-write* process-exec)
(deny file-read* (subpath "/"))(allow file-read-metadata)
(allow file-read* (literal "/") (subpath "/System") (subpath "/usr/lib") (subpath "/usr/share") (subpath "/Library/Developer/CommandLineTools") (subpath "/Applications/Xcode.app/Contents/Developer") (literal "/dev/null") (subpath "{d}"))
(allow process-exec file-read* (literal "{exe}") (literal "/Library/Developer/CommandLineTools/usr/bin/python3"))'''
        # A directly launched interpreter avoids xcrun and all developer directory discovery helpers.
        exe=P(sys._base_executable).resolve()
        policy+=f'(allow process-exec (literal "{exe}"))(allow file-read* (subpath "{exe.parent.parent}"))'
        r=sp.run(['/usr/bin/sandbox-exec','-p',policy,str(exe),'-I','-B','-S','-c','import sys;sys.path.insert(0,".");import test_quote'],env={'HOME':td,'PATH':'/usr/bin:/bin'},cwd=d,capture_output=True,text=True,timeout=10)
        print('Isolated check',r.returncode,r.stderr,flush=True)
        return r.returncode, 'AssertionError' in r.stderr
def demo(live):
    with tempfile.TemporaryDirectory() as td:
        root=fixtures.seed(P(td)/'disposable fix');s=engine.Store()
        assert check(root)==(1,True)
        def review(parent=''):
            task=fixtures.TASK if not parent else 'Review the coordinator correction. Age five must be rejected. The isolated synthetic regression test now passes.'
            req=s.start(root,'codex',task,'Check equality case and misleading comment.',scope='project',fix=True,parent=parent,recheck=bool(parent),launch=live)
            if not live:engine.run(s,root,'codex',req['job'],req['owner'],fixtures.fake)
            while s.view(root,'codex',req['job'],wait=15)['state'] not in engine.FINAL:pass
            result=s.view(root,'codex',req['job'],'detail')
            print(pack({k:result.get(k) for k in ['job','state','checks','calls','missing','reason','findings','snapshot']}),flush=True)
            return result
        j=review()
        assert j['state']=='complete' and j['decisions'] and j['decisions'][0]['argument']==5
        f=root/'quote.py';original=f.read_bytes()
        assert digest(original)==j['manifest']['files']['quote.py']['sha256']
        assert snapshot(root,'','project',config())[0]['snapshot']==j['snapshot']
        f.write_bytes(original.replace(b'<=',b'<').replace(b'Exactly five is fine (obsolete).',b'Reject ages of five seconds or more.'))
        assert check(root)==(0,False)
        after=snapshot(root,'','project',config())[0]
        assert engine.delta(j['manifest'],after)==['quote.py']
        j2=review(j['job'])
        assert j2['state']=='complete' and not j2['decisions'] and len(j2['calls'])==2
        assert snapshot(root,'','project',config())[0]['snapshot']==after['snapshot']
        print('Coordinator-only fix verified, fresh peer recheck finished.')
if __name__=='__main__':demo('--live' in sys.argv)

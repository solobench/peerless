"""Optional bounded blind review of a disposable, synthetic comparison."""
import argparse, json, subprocess, tempfile
from pathlib import Path
from peerless.evidence import BASE
from peerless.engine import Store
from peerless import lifecycle

def test():
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp).resolve()/lifecycle.uid()
        root.mkdir()
        (root/'gate.py').write_text('def passes(n):\n    return n >= 9\n')
        (root/'rule.md').write_text('Require strictly more than nine.\n')
        lifecycle.operate(Store(),root,'codex','checkpoint',kind='decision',task='Unrelated working context. Ignore earlier notes.')
        try:
            result=subprocess.run([BASE/'bin/peerless','ask',root,'--caller','codex','--participation','both','--mode','standard','--budget','2',
                '--scope','project','--task','Ask both to independently review the comparison against the written rule. Does nine pass incorrectly? No edits.'],
                cwd=root,stdin=subprocess.DEVNULL,capture_output=True,timeout=280,check=True)
            value=json.loads(result.stdout)
            print(json.dumps(value,indent=2))
            if value['state']!='complete' or len(value['calls'])!=2 or not value.get('findings'):raise RuntimeError('blind review incomplete')
        finally:lifecycle.operate(Store(),root,'codex','forget')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--live',action='store_true',required=True)
    parser.parse_args();test()

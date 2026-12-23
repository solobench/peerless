"""Draws the real run in docs/real-test.md as an animation: python3 tools/media/real_test.py OUT FFMPEG   (macOS with swift)"""
import json, subprocess, sys, tempfile
from pathlib import Path
C='$ python3 -m unittest';P='$ peerless test "python3 -m unittest"'
A=[(C,''),('Ran 1 test in 0.000s','d'),('OK','g')]
G=[('$ git status --short',''),('MM invite.py','y')]
X=[(P,''),('FAILED  python3 -m unittest  on the staged files, 4.4 s','r'),('FAIL: test_closed_at_deadline (test_invite.Invite)','d'),('AssertionError: True is not false','d')]
Z=[('$ git add invite.py','')]
Q=[(P,''),('PASSED  python3 -m unittest  on the staged files, 3.61 s','g')]
K=[('$ peerless check --tests-only',''),('OK  Your tests pass on exactly this version.','g'),('Nobody reviewed it','d')]
T=['Your test passes on the file on your screen.','But you forgot git add. Git still has the old version.','Peerless tests what Git will commit.','Stage the fix, test again, commit.']
def typed(done,block):
    c=block[0][0];return [(done+[(c[:n]+'▋','')],w) for n,w in ((2,.5),(2+(len(c)-2)//2,.18),(len(c),.35))]
def shots():
    f=[]
    def add(cap,done,block,hold):
        f.extend((cap,l,w) for l,w in typed(done,block)); 
        if len(block)>1:f.append((cap,done+block,hold))
        return done+block
    s=add(0,[],A,1.8);add(1,s+[('','')],G,2.4)
    s=add(2,[],X,3.6)
    s=add(3,[],Z,0);s=add(3,s,Q,1.5);add(3,s+[('','')],K,3.8)
    return f


def draw(out,ff,name,**size):
    f=shots()
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);(d/'j').write_text(json.dumps(dict(size,frames=[{'cap':T[c],'lines':l} for c,l,_ in f])))
        subprocess.run(['swift',str(Path(__file__).with_name('draw.swift')),d/'j',d],check=True)
        lst=''.join(f"file '{d}/f{i:03}.png'\nduration {x[2] or .1}\n" for i,x in enumerate(f));(d/'l').write_text(lst+f"file '{d}/f{len(f)-1:03}.png'\n")
        subprocess.run([ff,'-v','error','-y','-f','concat','-safe','0','-i',d/'l','-vf','fps=20,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=none:diff_mode=rectangle','-loop','0',Path(out)/(name+'.gif')],check=True)


if __name__=='__main__':
    draw(*sys.argv[1:3],'real-test',w=1200,h=450,cap=40,mono=26,pad=48,top=52)
    draw(*sys.argv[1:3],'real-test-phone',w=640,h=610,cap=38,mono=25,pad=34,top=100)

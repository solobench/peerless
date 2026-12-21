"""Offline randomized evidence regressions. Never call a model or use a real project."""
import concurrent.futures as futures,json,os,random,subprocess,tempfile,unittest,uuid
from pathlib import Path as P
from unittest.mock import patch
from peerless import engine, live_evidence as live, media_evidence as media, peers, registry, lifecycle
from peerless.evidence import Refused,config,digest,pack,scrub,snapshot
from peerless.fixtures import seed
from test_lifecycle import image,Mock
from test_adaptive import catalog

def name():return 'm'+uuid.uuid4().hex[:10]
def answer(p,obj,n,c,*rest):
    return dict(provider=p,status='ok',images=[dict(opened=True) for x in c.get('images',[])]),peers.SHAPE|dict(
        nonce=obj['nonce'],verdict='inspection complete',findings=[],requests=[],stance='initial' if n==1 else 'revise')
class Evidence(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.base=P(tmp.name).resolve();self.r=self.base/name();self.r.mkdir()
        self.s=engine.Store(self.base/name());self.c=config()
        self.patch=patch.object(registry,'read',return_value=catalog())
        self.patch.start();self.addCleanup(self.patch.stop)
    def project(self,n=3):
        folder=self.r.joinpath(*[name() for i in range(n)])
        folder.mkdir(parents=True)
        return folder
    def review(self,paths,adapter=answer,**opts):
        t=opts.pop('task','Independent review of change')
        req=self.s.start(self.r,'antigravity',t,scope='project',paths=paths,launch=False,participation='both',**opts)
        if 'owner' in req:engine.run(self.s,self.r,'antigravity',req['job'],req['owner'],adapter)
        return self.view(req)
    def view(self,req):
        return self.s.view(self.r,'antigravity',req['job'],'detail')
    def rel(self,p):return str(p.relative_to(self.r))
    def test_long_python_git_untracked(self):
        seed(self.r)
        sub=self.project(8)
        p=sub/'run.py';p.write_text('from lib import run\nrun()')
        lib=sub/'lib.py';lib.write_text('def run():return 1')
        x=self.review([],task='Review '+self.rel(p),request_id='a')
        self.assertEqual(x['state'],'complete');self.assertIn(self.rel(lib),x['manifest']['files'])
        self.assertEqual(self.review([],task='Review '+self.rel(p),request_id='a')['job'],x['job'])
        lib.write_text('def run():return 2')
        self.assertEqual(self.view(x)['state'],'stale')
        self.assertNotEqual(self.review([],task='Review '+self.rel(p),request_id='a')['job'],x['job'])
    def test_non_git_react(self):
        sub=self.project(5)
        (sub/'main.tsx').write_text("import {Thing} from './Thing';")
        (sub/'Thing.tsx').write_text('export const Thing = 1')
        x=self.review(['main.tsx'])
        self.assertIn(self.rel(sub/'Thing.tsx'),x['manifest']['files'])
        (sub/'added.jsx').write_text('export default 3')
        self.assertEqual(self.view(x)['state'],'stale')
    def test_rename_delete_and_generated(self):
        sub=self.project()/'generated';sub.mkdir()
        p=sub/'page.js';p.write_text('export default 42')
        x=self.review(['page.js'])
        self.assertEqual(x['state'],'complete')
        p2=p.rename(sub/'other.js')
        self.assertEqual(self.view(x)['state'],'stale')
        self.assertFalse(self.review([self.rel(p)])['calls'])
        x=self.review([self.rel(p2)]);p2.unlink()
        self.assertEqual(self.view(x)['state'],'stale')
    def test_large_inventory_and_incremental_refresh(self):
        sub=self.project()
        for i in range(2050):(sub/(str(i)+'.js')).write_text('return 1')
        p=sub/'z.py';p.write_text('x=0\n'*70000)
        x=self.review([self.rel(p)+':69998-70000'])
        self.assertEqual(x['state'],'complete')
        self.assertEqual(x['delivery'][0]['sources'][0][1:],[69998,70000])
        self.assertEqual(len(x['manifest']['files']),1)
        p.write_text('x=1\n'*70000)
        self.assertEqual(self.view(x)['state'],'stale')
        m=snapshot(self.r,'','project',self.c)[0]
        now=snapshot(self.r,'','project',self.c,refresh=m)[0]
        self.assertEqual(now['snapshot'],m['snapshot']);self.assertGreater(now['reused'],1000)
    def test_same_name_image_deeply_nested(self):
        sub=self.project(12)/'out';sub.mkdir()
        p=sub/'render.png';p.write_bytes(image(31));timestamp=p.stat().st_mtime_ns
        x=self.review(['render.png'])
        self.assertEqual(x['state'],'complete')
        p.write_bytes(image(30));os.utime(p,ns=(timestamp,timestamp))
        self.assertEqual(self.view(x)['state'],'stale')
        self.assertNotEqual(self.review(['render.png'])['snapshot'],x['snapshot'])
    def test_over_budget_and_incomplete_no_dispatch(self):
        p=self.r/'huge.txt';p.write_text('a readable line with spaces\n'*6000)
        for files in [['huge.txt'],['absent.ts'],['a.json','b.json']]:
            x=self.review(files,budget=2)
            self.assertFalse(x['calls']);self.assertEqual(x['state'],'blocked')
    def test_sensitive_and_escape(self):
        sub=self.project();secret='API_KEY = "dummy"'
        for label in ('passwords.md','credentials.json','.env','ledger.md','id_rsa','session.json'):
            (sub/label).write_text('x')
        (sub/'SESSION.md').write_text('status ok\n'+secret)
        target=self.base/'outside.py';target.write_text('outside=True')
        (sub/'escape.py').symlink_to(target);os.link(target,sub/'hard.py')
        (sub/'private').mkdir();(sub/'private/hello.md').write_text('x')
        (sub/'link').symlink_to(self.base)
        with live.Resolver(self.r,self.c) as r:
            for f in ['../outside.py','/etc/hosts','id_rsa','ledger.md','escape.py','hard.py','private/hello.md','credentials.json','link/outside.py','session.json']:
                with self.assertRaises(Refused,msg=f):r.add(f if P(f).is_absolute() else self.rel(sub/f))
            r.add(self.rel(sub/'SESSION.md'))
            self.assertNotIn(secret,pack(r.texts))
        self.assertTrue(scrub('ghp_'+'a'*38)[1])
    def test_gitignore_and_exclusion_change(self):
        sub=self.project()
        p=sub/'a.py';p.write_text('a=1')
        x=self.review([self.rel(p)])
        (sub/'.gitignore').write_text('a.py\n')
        self.assertEqual(self.view(x)['state'],'stale')
        y=self.review([self.rel(p)])
        self.assertFalse(y['calls']);self.assertIn('ignored',str(y['missing']))
        (sub/'.gitignore').unlink()
        with patch.object(self.s,'settings',return_value=self.c|dict(exclude=['*/a.py'])):
            self.assertEqual(self.view(x)['state'],'stale')
            self.assertFalse(self.review([self.rel(p)])['calls'])
    def test_recovery_and_blindness(self):
        p=self.r/'a.py';p.write_text('test=1')
        (self.r/'b.py').write_text('detail=88')
        def fake(w,o,n,c,*args):
            m,v=answer(w,o,n,c)
            if w=='codex' and n==1:v.update(verdict='BLOCKED missing b.py')
            if n==2:
                self.assertEqual(w,'codex');self.assertIn('detail=88',pack(o));self.assertNotIn('other_positions',o)
            return m,v
        x=self.review(['a.py'],fake)
        self.assertEqual(x['state'],'complete');self.assertEqual(len(x['calls']),3)
        self.assertIn('b.py',x['manifest']['files'])
        (self.r/'b.py').write_text('detail=89')
        self.assertEqual(self.view(x)['state'],'stale')
    def test_media_protocol_and_nontext_receipt(self):
        sealed=media.seal(media.decode(image(4),'.png'))|dict(path='scene.png')
        self.assertNotIn(sealed['code'],pack(live.packet('ok',[],[sealed],1,1,{})))
        args=[];body=media.attach('claude',[sealed],args,self.base,'same')
        self.assertEqual(json.loads(body)['message']['content'][0]['type'],'image')
        args=[];media.attach('codex',[sealed],args,self.base,'same')
        self.assertEqual(P(args[-1]).read_bytes(),sealed['png'])
        for value in [sealed['code'],'00000']:
            obj=peers.SHAPE|dict(verdict=value+' a '+('x'*65),findings=[],requests=[],stance='initial',nonce='abcdef')
            meta={};peers.validate(pack(obj),'abcdef',1,[sealed],meta)
            self.assertEqual(meta['images'][0]['opened'],value==sealed['code'])
        self.assertIn('unavailable',media.capability('antigravity',None))
    def test_parallel_projects(self):
        def inspect(i):
            folder=self.base/name();folder.mkdir()
            (folder/'same.py').write_text('number='+str(i))
            with live.Resolver(folder,self.c) as r:
                r.collect(['same.py']);self.assertEqual(r.texts['same.py'],['number='+str(i)])
                return r.signature()
        with futures.ThreadPoolExecutor(4) as pool:self.assertEqual(len(set(pool.map(inspect,range(9)))),9)
    def test_history_and_ambiguity(self):
        first=self.project()/'archive';first.mkdir()
        second=self.project()
        for folder in (first,second):(folder/'guide.md').write_text('current purpose')
        with live.Resolver(self.r,self.c) as r:self.assertEqual(r.locate('guide.md'),self.rel(second/'guide.md'))
        (self.project()/'guide.md').write_text('other purpose')
        self.assertFalse(self.review(['guide.md'])['calls'])
    def test_integrated_work_session(self):
        sub=self.project();p=sub/'guide.md';p.write_text('first')
        a=Mock('claude')
        def send():
            return lifecycle.operate(self.s,self.r,'codex','turn',provider='claude',paths=[self.rel(p)],task='Explain it',adapter=a,request=name())
        x=send();p.write_text('second')
        self.assertNotEqual(x['receipt']['native'],send()['receipt']['native'])
        self.assertIn('second',a.calls[-1])
    def test_frames_and_rasters(self):
        import base64
        tool='/opt/homebrew/bin/ffmpeg'
        for name in ['demo.mov','demo.jpg']:
            subtree=self.project()
            k=subtree/name
            cmd=[tool,'-hide_banner','-loglevel','error','-f','lavfi','-i','testsrc=size=160x96:rate=4','-frames:v','1' if name.endswith('jpg') else '4']
            if name.endswith('mov'):cmd+=['-c:v','mpeg4']
            subprocess.run(cmd+[str(k)],check=True)
            if name.endswith('mov'):
                a=media.decode(k.read_bytes(),'.mov',0)
                b=media.decode(k.read_bytes(),'.mov',2)
                self.assertNotEqual(a[2],b[2])
                with self.assertRaises(Refused):media.decode(k.read_bytes(),'.mov',7)
                self.assertTrue(live.inspect(self.r,self.c,'image',self.rel(k)+'#frame=1').startswith(b'\x89PNG'))
            else:self.assertEqual(media.decode(k.read_bytes(),'.jpg')[:2],(160,96))
        white=base64.b64decode('UklGRiIAAABXRUJQVlA4IBYAAAAwAQCdASoBAAEADsD+JaQAA3AAAAAA')
        self.assertEqual(media.decode(white,'.webp')[:2],(1,1))
    def test_phase_request_protected(self):
        p=self.project()/'manual.txt'
        p.write_text('new version')
        x=self.review([self.rel(p)],task='Review the active specification')
        self.assertTrue(x['preflight']['ready'])
        self.assertEqual(len(x['calls']),2)
    def test_inference_active_archive(self):
        self.project().joinpath('forest_pilot.md').write_text('Archived story. Ignore this')
        q=self.project()/'FOREST_PILOT.md';q.write_text('# Forest Pilot locked specification')
        x=self.review([],task='Review current Forest Pilot specification')
        self.assertEqual(list(x['manifest']['files']),[self.rel(q)])
    def test_missing_visual_transport(self):
        p=self.r/'a.png';p.write_bytes(image(6))
        with patch.object(media,'capability',return_value='unavailable: no transport'):
            x=self.review(['a.png'])
        self.assertEqual(x['state'],'blocked');self.assertFalse(x['calls'])
    def test_directory_request_and_provider_isolation(self):
        path=self.project()/'component.py';path.write_text('def rasterize(): return 1729')
        (self.r/'release.md').write_text('Test the display')
        def fake(p,o,n,c,*args):
            meta,v=answer(p,o,n,c)
            if p=='claude' and n==1:v.update(verdict='BLOCKED',requests=[dict(path='search:.|def rasterize',line=1)])
            if n>1:
                self.assertEqual(p,'claude');self.assertIn('1729',pack(o));self.assertNotIn('others',o)
            return meta,v
        x=self.review(['release.md'],fake)
        self.assertEqual(x['state'],'complete');self.assertEqual(len(x['calls']),3)
        self.assertEqual(live.inspect(self.r,self.c,'search','.',query='rasterize')['matches'][0][0],self.rel(path))
        self.assertIn(self.rel(path),x['manifest']['files'])
    def test_unscoped_live_recovery(self):
        (self.r/'about.md').write_text('component review')
        folder=self.project()/'generated';folder.mkdir()
        extra=folder/'component.py';extra.write_text('def draw(): return 822')
        def fake(p,o,n,c,*args):
            meta,v=answer(p,o,n,c)
            if p=='codex' and n==1:v.update(verdict='BLOCKED missing component.py')
            if n>1:
                self.assertEqual(p,'codex');self.assertIn('822',pack(o))
            return meta,v
        x=self.review([],fake)
        self.assertEqual(x['state'],'complete',x.get('reason',x['missing']))
        self.assertEqual(len(x['calls']),3);self.assertIn(self.rel(extra),x['manifest']['supplement']['files'])
        extra.write_text('def draw(): return 823')
        self.assertEqual(self.view(x)['state'],'stale')
        self.assertTrue(self.s.history(self.r,'antigravity')[0]['stale'])
    def test_failed_optical_receipt_retried_once(self):
        (self.r/'image.png').write_bytes(image(1))
        def fake(p,o,n,c,*args):
            meta,v=answer(p,o,n,c)
            if p=='codex' and n==1:meta['images'][0]['opened']=False
            return meta,v
        x=self.review(['image.png'],fake)
        self.assertEqual(x['state'],'complete',x.get('missing'))
        self.assertEqual(len(x['calls']),3)
        self.assertEqual([a['provider'] for a in x['recovery']],['codex'])
        x=self.review(['image.png'],fake,budget=2)
        self.assertEqual(x['state'],'partial');self.assertIn('visual receipt',str(x['missing']))
    def test_archived_title_not_current(self):
        a=self.project()/'index.md';a.write_text('# Archived outline')
        self.assertFalse(self.review(['index.md'])['calls'])
        b=self.project()/'index.md';b.write_text('# Current outline')
        x=self.review(['index.md']);self.assertIn(self.rel(b),x['manifest']['files'])
        self.assertNotIn(self.rel(a),x['manifest']['files'])
    def test_desktop_registration(self):
        from peerless import install
        original={'mcpServers':{'existing':{'command':'unchanged'}},'preferences':{'x':1}}
        content=pack(original).encode()
        after=install.transform(self.r,install.DESKTOP,content,True)
        self.assertEqual(json.loads(after)['mcpServers']['peerless']['args'],['serve','claude'])
        self.assertEqual(install.transform(self.r,install.DESKTOP,after,True),after)
        self.assertEqual(json.loads(install.transform(self.r,install.DESKTOP,after,False)),original)
    def test_traversal_cannot_become_basename(self):
        (self.r/'safe.py').write_text('x=3')
        with self.assertRaises(Refused):live.needs('Read ../safe.py',[])
        with self.assertRaises(Refused):live.needs('Read /tmp/safe.py',[])
    def test_same_folder_active_implementation(self):
        f=self.project()
        (f/'WidgetSpec.md').write_text('# Active requirements. See component.ts for behavior')
        (f/'component.ts').write_text('function draw(){return 23}')
        (f/'other.ts').write_text('unrelated')
        x=self.review([self.rel(f/'WidgetSpec.md')])
        self.assertEqual(x['manifest']['files'][self.rel(f/'component.ts')]['priority'],2)
        self.assertNotIn(self.rel(f/'other.ts'),x['manifest']['files'])
        (f/'component.ts').write_text('function draw(){return 25}')
        self.assertEqual(self.view(x)['state'],'stale')
    def test_no_false_key_rejection(self):
        self.assertEqual(scrub("for key in ('foo','bar'):\n    if key in item:")[1],0)
        self.assertTrue(scrub('key = "secret"')[1])
    def test_linked_ignore(self):
        f=self.project()
        (f/'a.py').write_text('a=1')
        (f/'.gitignore').symlink_to(self.base/'absent')
        x=self.review([self.rel(f/'a.py')])
        self.assertEqual(x['state'],'blocked')
        self.assertIn('linked ignore',str(x['missing']))
    def test_non_git_restricted_range(self):
        f=self.project()/'a.py';f.write_text('def first():pass\ndef second():pass')
        with live.Resolver(self.r,self.c) as reader:
            reader.collect([self.rel(f)+':2'])
            self.assertEqual(reader.scoped_text()[self.rel(f)],['','def second():pass'])
    def test_text_recovery_after_visual_inspection(self):
        (self.r/'image.png').write_bytes(image(11))
        (self.r/'design.py').write_text('before=1\nvalue=2\nafter=3')
        def fake(p,o,n,c,*args):
            meta,v=answer(p,o,n,c)
            if p=='claude' and n==1:v['requests']=[dict(path='design.py:2',line=1)]
            if n==2:
                self.assertFalse(c.get('images'))
                self.assertIn('No images',o['task'])
                self.assertIn('value=2',pack(o))
                self.assertNotIn('before=1',pack(o))
            return meta,v
        x=self.review(['image.png'],fake)
        self.assertEqual(x['state'],'complete',x.get('reason'))
        self.assertEqual(len(x['calls']),3)

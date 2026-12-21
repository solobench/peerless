"""Randomized acceptance projects, no generation and no access to native user sessions."""
import concurrent.futures as cf, itertools, json, os, random, shutil, sqlite3, struct, subprocess, sys, tempfile, time, unittest, uuid, zlib
from pathlib import Path as P
from unittest.mock import patch
from test_adaptive import catalog
from peerless.evidence import PROVIDERS, Refused, digest, pack
from peerless.fixtures import seed, fake, TASK
from peerless.engine import Store, run
from peerless import lifecycle as life, sessions, native, registry, visual, install, peers

def marker():return 'm'+uuid.uuid4().hex[:14]
def image(color):
    def chunk(tag,body):return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',128,64,8,2,0,0,0))+
            chunk(b'IDAT',zlib.compress((b'\0'+bytes([color,200,7])*64+bytes(192))*64))+chunk(b'IEND',b''))

class Mock(native.Adapter):
    def __init__(self,p):
        super().__init__(None,p)
        self.login='demo';self.calls=[];self.missing=False;self.fail=False;self.on_call=lambda:None
    def account(self):return self.login
    def validate_session(self,g):return not self.missing
    def send_turn(self,g,c,message,meta,owner):
        self.calls.append(message)
        self.on_call()
        if self.fail:raise TimeoutError()
        meta.update(usage=dict(input_tokens=123,output_tokens=6))
        return g['native'] or life.uid(),'ok'

class Lifecycle(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.base=P(d.name).resolve()
        self.r=self.folder()
        self.s=Store(self.base/'db')
        self.a=Mock('claude')
        patcher=patch.object(registry,'read',return_value=catalog())
        patcher.start();self.addCleanup(patcher.stop)
    def folder(self):
        r=self.base/marker();r.mkdir();return r
    def op(self,action='open',root=None,p='codex',**kw):
        return life.operate(self.s,root or self.r,p,action,**kw)
    def turn(self,**kw):
        return self.op('turn',task=kw.pop('task','Give a short answer'),adapter=self.a,provider='claude',**kw)
    def test_twenty_isolated_restarts(self):
        roots=[self.folder() for _ in range(20)]
        projects={};ids=set()
        for r in roots:
            value=marker()
            a=self.op('checkpoint',r,kind='decision',task=value)
            self.assertEqual(len(a['conversations']),3)
            for g in a['conversations'].values():
                self.assertNotIn(g['generation'],ids);ids.add(g['generation'])
            projects[r]=a['binding']['project'],value,a['conversations']
        self.assertEqual(len(set(x[0] for x in projects.values())),20)
        random.shuffle(roots);self.s=Store(self.s.state)
        for r in roots:
            for p in PROVIDERS:
                v=self.op('recover',r,p)
                k,code,saved=projects[r]
                self.assertEqual(v['binding']['project'],k)
                self.assertEqual([x['note'] for x in v['memory']],[code])
                self.assertEqual(v['conversations'],saved)
    def test_concurrent_hosts_and_projects(self):
        roots=[self.folder() for _ in range(3)]
        def start(pair):
            r,p=pair
            return life.operate(Store(self.s.state),r,p,'open',connection=marker())['binding']['project']
        with cf.ThreadPoolExecutor(9) as ex:
            ids=list(ex.map(start,itertools.product(roots,PROVIDERS)))
        self.assertEqual(len(set(ids)),3)
        for i in range(0,9,3):self.assertEqual(len(set(ids[i:i+3])),1)
        with self.s.db() as db:self.assertEqual(db.execute('select count(*) from session_generations').fetchone()[0],9)
    def test_move_copy_replacement(self):
        a=self.op();r=self.r.rename(self.folder()/marker())
        self.assertEqual(a['conversations'],self.op(root=r)['conversations'])
        duplicate=shutil.copytree(r,self.base/marker())
        b=self.op('duplicate',r,destination=duplicate)
        self.assertNotEqual(a['binding']['project'],b['binding']['project'])
        shutil.rmtree(r);r.mkdir()
        self.assertNotEqual(a['binding']['project'],self.op(root=r)['binding']['project'])
        seed(r);prev=self.op(root=r)
        shutil.rmtree(r/'.git');seed(r)
        self.assertNotEqual(prev['conversations'],self.op(root=r)['conversations'])
    def test_scoped_connection(self):
        self.op(connection='same')
        with self.assertRaises(Refused):self.op(root=self.folder(),connection='same')
        with self.assertRaises(Refused):self.op(root=P.home())
    def test_nested(self):
        a=self.op();child=self.r/marker();child.mkdir()
        own=self.op(root=child)                         # since 5.3 an opened subfolder has its own memory
        self.assertNotEqual(a['conversations'],own['conversations'])
        (child/'thing.md').write_text('value')
        self.assertNotIn(child.name,self.s.settings(self.r)['boundaries'])      # the parent still reads its files
        self.assertNotEqual(a['conversations'],self.op('nested',child)['conversations'])
        with self.assertRaises(Refused):self.op('checkpoint',task='note',paths=[child.name+'/thing.md'])
        self.assertIn(child.name,self.s.settings(self.r)['boundaries'])
    def test_two_worktrees(self):
        seed(self.r);keys={self.op()['binding']['project']}
        for _ in range(2):
            path=self.base/marker()
            subprocess.run(['/usr/bin/git','-c','core.hooksPath=/dev/null','worktree','add','-q','--detach',str(path),'HEAD'],cwd=self.r,check=True)
            keys.add(self.op(root=path)['binding']['project'])
        self.assertEqual(len(keys),3)
    def test_six_deliveries(self):
        for a,b in itertools.permutations(PROVIDERS,2):
            text=marker()
            self.op('handoff',p=a,task=text,provider=b)
            self.assertIn(text,pack(self.op('status',p=b)))
            self.assertNotIn(text,pack(self.op('status',p=a)))
            self.assertNotIn(text,pack(self.op('status',self.folder(),b)))
            mock=Mock(b)
            self.op('turn',p=a,task='Give a concise answer',provider=b,adapter=mock)
            self.assertIn(text,mock.calls[-1])
    def test_fresh_and_stream(self):
        a=self.op('checkpoint',kind='decision',task='required state')
        b=self.op('auto',task='Start a separate chat for this feature.')
        self.assertNotEqual(a['conversations'],b['conversations'])
        self.assertIn('required state',pack(b))
        self.assertEqual(a['conversations'],self.op('auto',task='Return to the previous task.')['conversations'])
        c=self.op('auto',task='Start fresh but keep the project decisions.')
        self.assertNotEqual(a['conversations'],c['conversations'])
        self.assertIn('required state',pack(c))
        self.op('auto',task='Close this project.')
        self.assertEqual(c['conversations'],self.op('auto',task="Continue yesterday's project.")['conversations'])
    def test_account_resume_and_expiry(self):
        x=self.turn()['receipt'];self.s=Store(self.s.state)
        self.assertEqual(self.turn()['receipt']['native'],x['native'])
        self.a.login='other'
        with self.assertRaises(Refused):self.turn()
        self.a.login=None
        with self.assertRaises(Refused):self.turn()
        self.a.login='demo';self.a.missing=True
        self.assertNotEqual(self.turn()['receipt']['native'],x['native'])
        with self.assertRaises(Refused):self.turn(task='Recall previous answer')
    def test_transaction_and_crash(self):
        with self.assertRaises(InterruptedError):
            with self.s.db() as db:
                life.open_project(db,self.r,'codex')
                raise InterruptedError()
        with self.s.db() as db:self.assertFalse(db.execute('select * from projects').fetchall())
        g=self.op()['conversations']['claude']['generation']
        with self.s.db() as db:db.execute("UPDATE session_generations SET owner='crashed',lease=1 WHERE id=?",(g,))
        self.s=Store(self.s.state)
        with self.assertRaises(Refused):self.turn()
        self.assertEqual(len(self.a.calls),0)
        self.op('fresh')
        self.assertEqual(self.turn()['receipt']['status'],'success')
    def test_network_and_duplicate(self):
        self.a.fail=True
        x=self.turn(request='req1')
        self.assertEqual(x['receipt']['status'],'uncertain')
        self.s=Store(self.s.state)
        for request in ('req1','req2'):
            with self.assertRaises(Refused):self.turn(request=request)
        self.assertEqual(len(self.a.calls),1)
    def test_incremental_dependencies(self):
        f=self.r/'part.txt';f.write_text(marker())
        self.op('checkpoint',task='retain decision',paths=[f.name],verified=True,kind='decision')
        a=self.turn(paths=[f.name]);b=self.turn(paths=[f.name])
        self.assertIn(f.read_text(),self.a.calls[0]);self.assertNotIn(f.read_text(),self.a.calls[1])
        self.assertEqual(a['receipt']['native'],b['receipt']['native'])
        f.write_text(marker())
        self.assertNotIn('retain decision',pack(self.op()))
        c=self.turn(paths=[f.name])
        self.assertNotEqual(c['receipt']['native'],b['receipt']['native'])
        self.assertIn(f.read_text(),self.a.calls[-1])
    def test_conflict_and_budget(self):
        f=self.r/'part.md';f.write_text('ready')
        with self.assertRaises(Refused):self.turn(budget=1)
        self.a.on_call=lambda:f.write_text('changed')
        self.assertIsNone(self.turn(paths=[f.name])['answer'])
    def test_updates_search_forget(self):
        for _ in range(9):self.op('checkpoint',task=marker())
        a=self.op('checkpoint',task='purple stencil',kind='task')
        b=self.op('checkpoint',task='bronze stencil',supersedes=a['record'],kind='task')
        with self.assertRaises(Refused):self.op('checkpoint',task='racing write',supersedes=a['record'])
        self.assertNotIn('purple stencil',pack(b))
        self.assertIn('bronze stencil',pack(self.op('status',task='stencil')))
        self.assertNotIn('bronze stencil',pack(self.op('forget-task')))
        self.op('forget')
        self.assertNotEqual(a['binding']['project'],self.op()['binding']['project'])
    def test_secrets_and_links(self):
        with self.assertRaises(Refused):self.op('checkpoint',task='password: fake')
        f=self.r/'bad.md';f.symlink_to(self.r/'file.md')
        with self.assertRaises((Refused,OSError)):self.op('checkpoint',task='test',paths=[f.name])
    def test_visual(self):
        f=self.r/'shape.png';f.write_bytes(image(9))
        x=lambda:self.op('visual',paths=[f.name])
        self.assertEqual(x()['changed_count'],2)
        self.assertTrue(x()['reused'])
        f.write_bytes(image(7));self.assertEqual(x()['origins'],[[0,0]])
    def test_isolated_review(self):
        seed(self.r,False)
        self.op('checkpoint',task='violet frog')
        req=self.s.start(self.r,'codex',TASK,scope='project',launch=False)
        packets=[]
        def verify(*a):
            packets.append(pack(a[1]));return fake(*a)
        run(self.s,self.r,'codex',req['job'],req['owner'],verify)
        self.assertTrue(packets);self.assertNotIn('violet frog',str(packets))
        self.assertEqual(self.op()['reviews'][0]['id'],req['job'])
    def test_hooks_status_no_model_or_scan(self):
        with patch('subprocess.Popen',side_effect=AssertionError('spawn')),patch('os.walk',side_effect=AssertionError('walk')):
            for p in PROVIDERS:
                sid=life.uid()
                data=dict(session_id=sid,conversationId=sid,cwd=str(self.r),workspacePaths=[str(self.r)],lastUserInput='discard this')
                for ev in ('SessionStart','Stop'):life.hook(self.s,p,ev,data)
            self.assertEqual(self.op('status')['inference_calls'],0)
            self.assertEqual(life.diagnostics(self.s)['projects'],1)
            self.assertNotIn(b'discard this',self.s.file.read_bytes())
    def test_git_init_and_move_inside(self):
        from peerless.evidence import snapshot
        a=self.op()
        seed(self.r)
        self.assertEqual(a['conversations'],self.op()['conversations'])
        other=self.folder()
        self.op(root=other)
        (other/'readme.md').write_text('other content')
        other.rename(self.r/'moved')
        m=snapshot(self.r,'','project',self.s.settings(self.r))[0]
        self.assertNotIn('moved/readme.md',m['files'])
    def test_local_only_work_lookup(self):
        (self.r/'part.txt').write_text('fn process_records()')
        result=self.turn(task='Locate process_records',paths=['part.txt'])
        self.assertEqual(result['inference_calls'],0)
        self.assertEqual(len(self.a.calls),0)
    def test_stale_or_lost_native(self):
        self.turn()
        with self.s.db() as db:db.execute("UPDATE session_generations SET updated=1 WHERE native IS NOT NULL")
        self.s=Store(self.s.state)
        self.assertIsNone(self.op()['conversations']['claude']['native'])
    def test_independent_evidence_and_mutation(self):
        seed(self.r,False)
        req=self.s.start(self.r,'codex',TASK,scope='project',launch=False)
        run(self.s,self.r,'codex',req['job'],req['owner'],fake)
        self.assertIn('Static assertion mismatch',pack(self.op('status',p='antigravity')))
        (self.r/'quote.py').write_text('def accept(age): return age < 5')
        self.assertNotIn('Static assertion mismatch',pack(self.op('status',p='claude')))
    def test_missing_native_identity(self):
        for wrong in [None,'latest','../folder','--last','ab']:
            with self.assertRaises(Refused):native.exact(wrong)
    def test_rollback_previous(self):
        base=self.base/marker()
        bridge=base/'.peerless'
        older='4.9.0'
        for version in [older,install.__version__]:
            folder=bridge/'releases'/version/'peerless';folder.mkdir(parents=True)
            (folder/'cli.py').touch()
        (bridge/'current').symlink_to('releases/'+older)
        install.manage(base,'install')
        self.assertEqual(os.readlink(bridge/'current'),'releases/'+install.__version__)
        self.assertEqual(os.readlink(bridge/'previous'),'releases/'+older)
        install.manage(base,'rollback')
        self.assertEqual(os.readlink(bridge/'current'),'releases/'+older)
        self.assertTrue(all(install.registered(base,p) for p in PROVIDERS))
        self.assertIn(install.GUIDANCE,(base/'.claude/CLAUDE.md').read_text())
        install.manage(base,'install')
        self.assertEqual(os.readlink(bridge/'current'),'releases/'+install.__version__)
    def test_rollback_without_the_python_of_the_older_version_changes_nothing(self):
        base=self.base/marker();bridge=base/'.peerless';before={}
        for version in ['5.3.0',install.__version__]:
            folder=bridge/'releases'/version/'peerless';folder.mkdir(parents=True);(folder/'cli.py').touch();f=bridge/'releases'/version/'peerless/install.py';f.parent.mkdir(parents=True,exist_ok=True);f.touch()
        (bridge/'current').symlink_to('releases/5.3.0');install.manage(base,'install')
        before={str(f):f.read_bytes() for f in base.rglob('*') if f.is_file() and 'backups' not in f.parts}
        with self.assertRaisesRegex(Refused,'nothing was changed: version 5.3.0 needs the Python'):install.manage(base,'rollback')
        self.assertEqual(os.readlink(bridge/'current'),'releases/'+install.__version__)
        self.assertEqual({str(f):f.read_bytes() for f in base.rglob('*') if f.is_file() and 'backups' not in f.parts and str(f) in before},before)
    def test_failed_upgrade_keeps_the_rollback_target(self):
        base=self.base/marker();bridge=base/'.peerless'
        for version in ['4.8.0','4.9.0',install.__version__]:
            folder=bridge/'releases'/version/'peerless';folder.mkdir(parents=True);(folder/'cli.py').touch()
        (bridge/'current').symlink_to('releases/4.9.0');(bridge/'previous').symlink_to('releases/4.8.0')
        original=install.put
        def fail(path,before,after):
            if path==base/'.claude.json':raise Refused('concurrent change')
            original(path,before,after)
        with patch.object(install,'put',fail),self.assertRaisesRegex(Refused,'concurrent change'):install.manage(base,'install')
        self.assertEqual([os.readlink(bridge/x) for x in ('current','previous')],['releases/4.9.0','releases/4.8.0'])
    def test_different_provider_stream_recovery(self):
        x=self.op('separate',task='backend work')
        y=self.op('recover',p='antigravity',connection=marker())
        self.assertEqual(x['binding']['stream'],y['binding']['stream'])
        self.assertEqual(x['conversations'],y['conversations'])
    def test_native_onboarding_replacement(self):
        d=self.folder()
        peers.sandbox('antigravity',d,True)
        f=d/'.gemini/antigravity-cli/cache/onboarding.json'
        f.unlink(missing_ok=True);f.write_text('{}')
        peers.sandbox('antigravity',d,True)
        self.assertFalse(f.is_symlink())
    def test_preserve_hooks(self):
        for p,rel in install.HOOKS.items():
            base={'other':{}} if p=='antigravity' else {'hooks':{'Stop':[{'hooks':[dict(type='command',command='other')]}]}}
            original=pack(base)
            install.hooks(self.base,p,base,True);install.hooks(self.base,p,base,True)
            install.hooks(self.base,p,base,False)
            self.assertEqual(pack(base),original)

if __name__=='__main__':unittest.main()

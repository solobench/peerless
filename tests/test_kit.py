import unittest, json, tempfile, os, subprocess
from pathlib import Path
from unittest.mock import patch
from peerless.fixtures import seed,pack,PROVIDERS,config
from test_adaptive import catalog
from peerless.evidence import Refused,BASE,snapshot,self_command
from peerless import brief, routing, compatibility, planner, engine, peers, registry
class Kit(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.d=Path(self.t.name).resolve()
        self.r=seed(self.d/'approval')
    def test_compact_status(self):
        source=dict(state='challenge',job='a',caller='codex',remaining=3,missing=[],health={'claude':'ok'},
                    notices=['fallback'],routing=dict(tier='complex'),seats=['claude'],coordinator=dict(setup='cmd'),next='poll')
        shorter=engine.compact_status(source)
        self.assertLess(len(pack(shorter)),len(pack(source)))
        for k in ['remaining','missing','state','health','notices','next','job']:self.assertEqual(source[k],shorter[k])
    def test_no_network_preview(self):
        with patch.object(registry,'read',side_effect=AssertionError('unexpected discovery')),patch.object(peers,'invoke',side_effect=AssertionError('unexpected generation')):
            obj=brief.preview(self.r,'codex','Ask both to review the code','standard','project')
        self.assertEqual(obj['network_calls'],0)
        self.assertEqual(len(obj['participants']),2)
        self.assertNotEqual(obj['briefs']['claude']['focus'],obj['briefs']['antigravity']['focus'])
    def test_kit(self):
        kit=Path(__file__).parent/'data'/'kit'
        out=brief.kit_preview(kit/'example.json',kit/'selection.json')
        self.assertEqual(len(out['briefs']),3)
        for x in out['briefs']:
            self.assertTrue({'rule','function'}<=x['evidence'].keys())
            self.assertNotIn('other',x['evidence'])
        bad=self.d/'bad.json';bad.write_text('{"extra":[[],[],[]],"effort":"max"}')
        with self.assertRaises(Refused):brief.kit_preview(kit/'example.json',bad)
    def test_proposal(self):
        valid=dict(goal='g1',focus='math',extra=['e1'])
        for value in [valid|dict(effort='max'),valid|dict(goal='g2'),valid|dict(extra=['outside']),valid|dict(extra=['e1']*4),valid|dict(focus='shell')]:
            with self.assertRaises((ValueError,Refused)):brief.proposal(pack(dict(checks=[value])),{'g1'},['e1'])
        self.assertTrue(brief.proposal(pack(dict(checks=[valid])),{'g1'},['e1']))
    def test_critical_briefs(self):
        task='Review data integrity across components'
        m,ev,_=snapshot(self.r,task,'project',config())
        r=planner.classify(task,'codex')
        c=brief.compile_packet(task,r,m,ev,'codex',r['peers'])
        for p in r['peers']:
            self.assertEqual(brief.deliver(c,p,ev)['evidence']['excerpts'],ev['excerpts'])
        self.assertNotIn('return age',pack(brief.planning_input(task,r,c)))
        self.assertTrue(c['goals']['g1']['tests'])
    def test_no_effort_exception_even_at_impasse(self):
        for p in PROVIDERS:
            for role in ('planning','reading','independent','challenge','resolution','synthesis'):
                with self.assertRaises(Refused):routing.plan('council',catalog(),[p],efforts={p:'max'},phase=role,disputed=True)
    def test_source_only_on_demand(self):
        s=engine.Store(self.d/'db')
        j=s.start(self.r,'codex','Locate method accept',scope='project',launch=False)
        engine.run(s,self.r,'codex',j['job'],j['owner'])
        view=s.view(self.r,'codex',j['job'],'detail')
        self.assertIn('def accept(age)',pack(view['local']))
        self.assertNotIn(b'def accept(age)',s.file.read_bytes())
        (self.r/'quote.py').write_text('new value\n')
        view=s.view(self.r,'codex',j['job'],'detail')
        self.assertEqual(view['state'],'stale')
        self.assertNotIn('excerpt',pack(view['local']))
    def test_no_premium_on_high_impact_reading(self):
        for task in ['Summarize quantitative finance notes','Extract a data integrity definition','Read the statistical validation document','Locate the migration method']:
            r=planner.classify(task,'codex',quant=True)
            self.assertIn(r['tier'],('reading','local'))
            self.assertFalse(r['peers'])
    def test_one_failure_with_two_citations(self):
        actual=dict(path='quote.py',line=3,severity='high')
        evidence=dict(path='test_quote.py',line=3,severity='medium')
        opinions={'claude':dict(stance='initial',findings=[actual,evidence]),'codex':dict(stance='initial',findings=[actual])}
        self.assertFalse(routing.dispute(opinions,[dict(source='quote.py',line=3,assertion=3,test='test_quote.py',passed=False)]))
        self.assertTrue(routing.dispute(opinions,[]))
    def test_bounded_debate(self):
        r=planner.classify('Review the boundary bug and debate this once','codex','standard')
        self.assertEqual((r['tier'],len(r['peers'])),('bounded',2))
    def test_compatibility(self):
        report=compatibility.inspect()
        self.assertEqual(set(report),set(PROVIDERS))
        for p in PROVIDERS:
            self.assertNotIn('token-saving-mods/',pack(report[p]))
    def test_capped_cli(self):
        for p in PROVIDERS:
            c=config();c['efforts'][p]='max'
            with self.assertRaises(Refused):peers.validate_dispatch(p,c)
    def test_local_command(self):
        def remove_synthetic():
            from peerless import lifecycle
            store=engine.Store()
            with store.db() as db:present=lifecycle.resolve_project(db,self.r)[1]
            if present:lifecycle.operate(store,self.r,'codex','forget')
        self.addCleanup(remove_synthetic)
        for cmd in ('preview','ask'):
            result=subprocess.run(self_command(cmd,str(self.r),'--task','Locate the accept method'),capture_output=True,check=True,timeout=30)
            d=json.loads(result.stdout)
            if cmd=='preview':self.assertEqual(d['network_calls'],0)
            else:self.assertEqual(d['calls'],[])
    def test_gating(self):
        from peerless import optimization
        trials=[dict(feature='planner',host='codex',domain='code',mode='deep',measured=True,held_out=True,
                     same_question=True,same_coverage=True,critical_misses=0,verified_after=1,verified_before=1,
                     false_after=0,false_before=0,pools={'codex':[1,2]},snapshot=str(x)) for x in range(3)]
        check=lambda:optimization.enabled('planner','codex','code','deep',trials)
        self.assertTrue(check())
        for field,value in [('measured',False),('same_question',False),('critical_misses',1),('false_after',1),('pools',{'codex':[3,2]}),('same_coverage',False)]:
            old=trials[0][field];trials[0][field]=value;self.assertFalse(check());trials[0][field]=old
    def test_budgeted_planner(self):
        from peerless import optimization
        from peerless.fixtures import fake
        for i in range(12):(self.r/f'component{i}.py').write_text(f'def handler{i}():\n    return 1\n'+'# example non-executable supporting description\n'*18)
        s=engine.Store(self.d/'store')
        req=s.start(self.r,'codex','Review the code. Compare all components.',scope='project',launch=False,peer='claude')
        roles=[]
        def responder(p,payload,n,c,*args):
            roles.append(c['phase'])
            if c['phase']=='planning':
                self.assertEqual(c['efforts'][p],'low')
                self.assertNotIn('non-executable',pack(payload))
                return dict(status='ok'),dict(checks=[])
            meta,r=fake(p,payload,n,c,*args);r['requests']=[];return meta,r
        with patch.object(optimization,'enabled',side_effect=lambda f,*a:f=='planner'),patch.object(registry,'read',return_value=catalog()):
            engine.run(s,self.r,'codex',req['job'],req['owner'],responder)
        # Single reviewer already receives the useful packet. No extra planner for one recipient.
        self.assertEqual(roles,['independent'])
    def test_worker_controls(self):
      with patch.object(registry,'read',return_value=catalog()):
        for p in PROVIDERS:
              from test_adaptive import chosen
              c=config();d=self.d/p;d.mkdir()
              with self.assertRaises(Refused):peers.command(p,c,d,'harmless')          # 'newest' is a setting, not a model
              c['models']=chosen()
              args,env,_,_=peers.command(p,c,d,'harmless')
              self.assertEqual(env['PEERLESS_CHILD'],'1')
              if p=='codex':
                  for k in ('--ignore-user-config','plugins','hooks','multi_agent'):self.assertIn(k,args)
              if p=='claude':
                  for k in ('--safe-mode','--strict-mcp-config','--disable-slash-commands'):self.assertIn(k,args)
              if p=='antigravity':
                  self.assertNotEqual(str(Path.home()),env['HOME']);self.assertIn('mcp(*)',pack(args))
    def test_distinct_usage_conventions(self):
        from peerless import meter
        row=meter.tokens('antigravity',dict(input_tokens=2914,cache_read_tokens=7882,output_tokens=4175,total_tokens=7089))
        self.assertEqual(row['cache_read'],7882)
        self.assertEqual(row['input_total']+row['output'],row['native_total'])
        row=meter.tokens('claude',dict(input_tokens=2,cache_read_input_tokens=300,cache_creation_input_tokens=500,output_tokens=88,thinking_tokens=40))
        self.assertEqual(row['input_total']+row['output'],890)
if __name__=='__main__':unittest.main(verbosity=2)

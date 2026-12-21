"""Regression tests for legacy worker, authentication and response contract failures."""
import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from peerless import peers, native, registry
from peerless.evidence import pack, config, Refused

class PeerRepair(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.d=Path(t.name).resolve()
        self.c=config()|dict(tier='complex',mode='deep',phase='independent',policy_task='NEVER_SEND_TO_LOGIN')
        self.reply=peers.SHAPE|dict(nonce='e823d12abccddcab',findings=[],stance='initial',requests=[])
    def test_contract_per_nonce_and_phase(self):
        for n in (1,2,3,4):
            spec=peers.response_schema(self.c,self.reply['nonce'],n)
            self.assertEqual(spec['properties']['nonce']['enum'],[self.reply['nonce']])
            self.assertEqual(spec['properties']['stance']['enum'],['initial'] if n==1 else ['uphold','revise','withdraw'])
            self.assertEqual(spec['properties']['requests']['maxItems'],3)
            for node in [spec,*spec['$defs'].values()]:
                self.assertFalse(node['additionalProperties'])
                self.assertEqual(set(node['properties']),set(node['required']))
        spec=peers.response_schema(dict(tier='reading'),'b',1)
        self.assertEqual(spec['properties']['nonce']['enum'],['b'])
        self.assertNotIn('stance',spec['properties'])
    def test_strict_reply(self):
        payload=pack(self.reply)
        self.assertEqual(peers.validate(payload,self.reply['nonce'],1)['nonce'],self.reply['nonce'])
        with self.assertRaisesRegex(peers.ProtocolError,'nonce mismatch'):peers.validate(payload,'other',1)
        # Since 5.0 a wrong stance label is normalised for the round instead of discarding the reply.
        self.assertEqual(peers.validate(payload,self.reply['nonce'],2)['stance'],'uphold')
        for extra in (dict(other=3),dict(requests=[dict(path='a',line=1)]*4),dict(findings=[{}])):
            with self.assertRaises(peers.ValidationError):peers.validate(pack(self.reply|extra),self.reply['nonce'],1)
    def test_contract_file_is_private(self):
        spec=peers.response_schema(self.c,'test',1)
        with patch.object(peers,'validate_dispatch'):
            args,env,cwd,stdin=peers.command('codex',self.c|dict(output_schema=spec),self.d,'private')
        path=Path(args[args.index('--output-schema')+1])
        self.assertEqual(path.parent,self.d)
        self.assertEqual(json.loads(path.read_text()),spec)
        self.assertIn('--ephemeral',args)
        self.assertNotIn('private',args)
    def test_native_ready_is_control_only(self):
        with patch.object(peers,'validate_dispatch'),patch.object(registry,'authorization',return_value='account'),patch.object(native,'process') as proc:
            child=proc.return_value.__enter__.return_value
            child.returncode=0;child.communicate.return_value=(b'{"type":"control_response","response":{"request_id":"ready","subtype":"success"}}\n',b'')
            peers.prepare_claude(self.c,self.d,'account')
            args,cwd,env,seconds=proc.call_args.args
            self.assertFalse(cwd.exists())
            self.assertEqual(cwd.parent,self.d)
            self.assertNotIn('NEVER_SEND_TO_LOGIN',str(proc.call_args))
            self.assertIn('--safe-mode',args);self.assertIn('--strict-mcp-config',args)
            self.assertIn('--no-session-persistence',args)
            self.assertEqual(args[args.index('--tools')+1],'')
            self.assertEqual(args[args.index('--effort')+1],'high')
            self.assertEqual(json.loads(child.communicate.call_args.args[0]),dict(type='control_request',request_id='ready',request=dict(subtype='initialize')))
            self.assertFalse(any('TOKEN' in k or 'API_KEY' in k for k in env))
    def test_native_login_changed_or_not_ready(self):
        with patch.object(peers,'validate_dispatch'),patch.object(registry,'authorization',return_value='different'),patch.object(native,'process') as proc:
            with self.assertRaises(Refused):peers.prepare_claude(self.c,self.d,'account')
            proc.assert_not_called()
        with patch.object(peers,'validate_dispatch'),patch.object(registry,'authorization',return_value='account'),patch.object(native,'process') as proc:
            child=proc.return_value.__enter__.return_value
            child.returncode=0;child.communicate.return_value=(b'{}',b'')
            with self.assertRaises(Refused):peers.prepare_claude(self.c,self.d,'account')
    def test_one_failed_auth_preserves_other_peer(self):
        from peerless import engine
        from test_adaptive import catalog
        from peerless.fixtures import seed,fake
        root=seed(self.d/'demo',False)
        s=engine.Store(self.d/'private')
        def principal(p,state):
            if p=='claude':raise Refused('unable to confirm current provider account')
            return 'synthetic'
        with patch.object(registry,'read',return_value=catalog()),patch.object(native,'principal',side_effect=principal),patch.object(peers,'invoke',fake):
            job=s.start(root,'antigravity','Ask both to review the comparison',scope='project',mode='standard',launch=False,budget=2)
            engine.run(s,root,'antigravity',job['job'],job['owner'],adapter=peers.invoke)
            v=s.view(root,'antigravity',job['job'],'detail')
        self.assertEqual(v['state'],'partial')
        self.assertIn('codex',v['rounds'][0])
        self.assertIn('claude account verification failed before dispatch',v['missing'])
        self.assertTrue(all(x['provider']=='codex' for x in v['calls']))
    def test_misleading_login_text(self):
        self.assertNotEqual(peers.classify('reading login config: operation not permitted'),'blocked: sign-in')
        self.assertEqual(peers.classify('Not logged in · Please run /login'),'blocked: sign-in')

"""Reading each CLI's event stream, including format drift. Offline, synthetic streams."""
import json, unittest
from peerless import peers

REPLY = json.dumps({"nonce": "N1", "verdict": "ok", "findings": [], "assumptions": "", "counterexample": "",
                    "falsifier": "", "uncertainty": "", "stance": "initial", "requests": []})


class Decode(unittest.TestCase):
    def ok(self, p, events):
        self.assertEqual(peers.validate(peers.decode(p, events), 'N1', 1)['verdict'], 'ok')

    def test_current_shapes(self):
        self.ok('codex', [{'type': 'thread.started'}, {'type': 'item.completed', 'item': {'type': 'agent_message', 'text': REPLY}}])
        self.ok('claude', [{'type': 'system'}, {'type': 'result', 'result': REPLY, 'is_error': False}])
        self.ok('antigravity', [{'event': 'result', 'result': {'status': 'SUCCESS', 'response': REPLY}}])

    def test_drifted_shapes_fall_back_to_the_reply_object(self):
        # Renamed item type, extra trailing event, nested response field.
        self.ok('codex', [{'type': 'item.completed', 'item': {'type': 'assistant_message', 'content': [{'text': REPLY}]}}])
        self.ok('claude', [{'type': 'result', 'result': {'text': REPLY}}, {'type': 'telemetry'}])
        self.ok('antigravity', [{'event': 'final', 'output': {'message': REPLY}}])

    def test_plain_text_output_is_used_whole(self):
        self.ok('codex', [{'text': 'Review done.\n' + REPLY}])

    def test_tool_use_and_errors_still_refused(self):
        with self.assertRaises(peers.Refused):
            peers.decode('codex', [{'type': 'item.completed', 'item': {'type': 'command_execution'}}])
        with self.assertRaises(peers.Refused):
            peers.decode('claude', [{'type': 'result', 'is_error': True, 'result': 'Not logged in'}])
        with self.assertRaises(peers.Refused):
            peers.decode('antigravity', [{'event': 'result', 'result': {'status': 'ERROR', 'error': 'quota'}}])

    def test_no_reply_anywhere_gives_an_actionable_error(self):
        with self.assertRaisesRegex(peers.Refused, 'unrecognized CLI output format'):
            peers.decode('codex', [{'type': 'turn.completed'}])


if __name__ == '__main__':
    unittest.main()

"""Break the code on purpose, one change at a time, in throwaway copies. Every break must make its tests fail.

Usage: python tools/learning/mutants.py    (offline, about five minutes)
"""
import os, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ISO, LEARN = 'test_isolation_adversarial.', 'test_learning.'
# name, file, original text, broken text, tests that must notice
MUTANTS = [
    ('planner may change the evidence set', 'src/peerless/memory.py', "        if sorted(order)!=sorted(map(pack,extra)) or not set(shared)<=names:raise Refused('planner changed the evidence set')\n        extra=[own[k].pop(0) for k in order]", "        extra=[json.loads(k) for k in order]", LEARN + 'WhatItMayChange.test_a_planner_cannot_add_drop_repeat_or_rewrite_evidence'),
    ('a saved proposal changes normal reviews', 'src/peerless/engine.py', "        ev=memory.packet(ev,m,", "        from .learning import Book\n        planner=planner or Book(store,root,caller).planner()\n        ev=memory.packet(ev,m,", LEARN + 'WhatItMayChange.test_normal_reviews_ignore_a_saved_proposal'),
    ('planner gets the originals', 'src/peerless/memory.py', "copy.deepcopy(extra),copy.deepcopy(dict(nodes=nodes,deps=deps,texts=texts,used=size,room=limit-size))", "list(extra),dict(nodes=nodes,deps=deps,texts=texts,used=size,room=limit-size)", LEARN + 'WhatItMayChange.test_a_planner_cannot_reach_the_originals'),
    ('a claimed check counts as proof', 'src/peerless/learning.py', "source not in SOURCES[1:]: raise", "source not in SOURCES: raise", LEARN + 'WhatItLearnsFrom.test_nobody_can_claim_that_a_check_failed'),
    ('a one-time order loses evidence', 'src/peerless/memory.py', "order,shared=map(list,planner(task,", "order,shared=tuple(planner(task,", LEARN + 'WhatItMayChange.test_an_order_that_can_be_read_only_once_loses_nothing'),
    ('a restored proposal stays readable', 'src/peerless/learning.py', " and not (what == 'proposal' and gone & set(e['support']))", '', LEARN + 'Undo.test_an_older_database_does_not_bring_a_revoked_lesson_back'),
    ('commit scan gives up early', 'src/peerless/lifecycle.py', "            for page in range(12):", "            for page in range(4):", ISO + 'Crowding.test_thousands_of_withheld_commits_do_not_hide_an_allowed_one'),
    ('opinions count as proof', 'src/peerless/learning.py', "VERIFIED = ('static_check', 'owner_correction') ", "VERIFIED = ('static_check', 'owner_correction', 'reviewer_opinion', 'agreement') ", LEARN + 'WhatItLearnsFrom.test_opinions_agreement_silence_and_unrelated_tests_teach_nothing'),
    ('blocked files become a reason to learn', 'src/peerless/learning.py', "e['status'] == 'omitted' and e['omitted']]", "e['status'] != 'covered']", LEARN + 'WhatItLearnsFrom.test_blocked_and_missing_files_are_never_a_reason_to_learn'),
    ('revocation only in the database', 'src/peerless/learning.py', "        gone = self.revoked()\n", "        gone = set()\n", LEARN + 'Undo.test_an_older_database_does_not_bring_a_revoked_lesson_back'),
    ('derived results survive a retraction', 'src/peerless/learning.py', "kind IN ('run','proposal')\", (self.project,))", "kind IN ('none')\", ())", LEARN + 'Undo.test_retraction_removes_everything_that_depended_on_the_event'),
    ('harm is ignored', 'src/peerless/learning.py', "                harmed = [i for i, x in cases.items() if x['incumbent']['status'] == 'covered' != under(rule, x)['status']]", "                harmed = []", LEARN + 'Undo.test_harm_narrows_the_rule_and_order_does_not_matter'),
    ('lessons shared between folders', 'src/peerless/learning.py', "self.project = store.bind(db, self.root, caller)['project']", "self.project = 'shared'", LEARN + 'Isolation.test_a_lesson_stays_in_its_folder'),
    ('expired lessons still count', 'src/peerless/learning.py', "now + 86400 * config()['retention_days']", "now + 10 ** 10", LEARN + 'Undo.test_expiry_and_memory_off'),
    ('forgetting keeps lessons', 'src/peerless/lifecycle.py', "'facts','jobs','learning'):", "'facts','jobs'):", LEARN + 'Isolation.test_forgetting_the_project_removes_its_lessons'),
    ('any rule text is accepted', 'src/peerless/learning.py', "or r['action'] not in STRATEGIES: raise Refused('rule outside the allowlist')", "or False: raise Refused('rule outside the allowlist')", LEARN + 'WhatItMayChange.test_a_changed_database_row_cannot_smuggle_in_a_rule'),
    ('grader trusts cached results', 'tools/learning/grade.py', "if r.get('cached') or not r.get('run'):", "if False:", LEARN + 'Grader.test_sabotage_is_rejected'),
    ('grader skips missing results', 'tools/learning/grade.py', "        if k not in by: hard.append(f'no result for {k}')", "        if k not in by: by[k] = by['incumbent', k[1]]", LEARN + 'Grader.test_sabotage_is_rejected'),
    ('grader accepts one reviewer', 'tools/learning/grade.py', "    if hard or final['losses']: decision = 'REJECTED'", "    if hard: decision = 'REJECTED'", LEARN + 'Grader.test_sabotage_is_rejected'),
    ('commit messages cross the boundary', 'src/peerless/lifecycle.py', None, None, ISO + 'Neighbours.test_the_privacy_filter_and_the_folder_boundary_are_separate_protections'),
    ('size limit counts characters', 'src/peerless/lifecycle.py', None, None, ISO + 'Size'),
    ('reviewer choice uses other folders', 'src/peerless/meter.py', None, None, ISO + 'Routing'),
    ('blind review gets earlier results', 'src/peerless/engine.py', None, None, ISO + 'BlindAndSettings.test_blind_reviews_get_no_earlier_results_and_follow_ups_stay_blind'),
    ('a cut-off reply is completed', 'src/peerless/peers.py', "    reply=Reply.model_validate_json(json_object(raw))", "    reply=Reply.model_validate(dict(nonce=nonce,verdict='none',findings=[],assumptions='',counterexample='',falsifier='',uncertainty='',stance='initial',requests=[]))", 'test_compatibility.Compatibility.test_a_reply_cut_off_anywhere_is_never_accepted'),
]
PAIRS = {}      # texts for the four entries above, filled from mutants.json so the long product lines stay readable


def one(m):
    name, file, old, new, tests = m
    edits = PAIRS[name] if old is None else [(old, new)]
    with tempfile.TemporaryDirectory(prefix='peerless-mutant-') as t:
        copy = Path(t) / 'copy'; shutil.copytree(ROOT, copy, ignore=shutil.ignore_patterns('.git', '__pycache__', '*.egg-info'))
        def test(): return subprocess.run(['scripts/test.sh', *tests.split()], cwd=copy, capture_output=True, text=True, env=os.environ | dict(PYTHON=sys.executable))
        f = copy / file; text = f.read_text()
        for old, new in edits:
            if text.count(old) != 1: return name, f'NOT APPLIED ({text.count(old)} matches)', ''
            text = text.replace(old, new)
        f.write_text(text); r = test(); tail = r.stderr + r.stdout
        why = next((l.strip() for l in tail.splitlines() if l.startswith(('AssertionError', 'peerless.', 'KeyError', 'TypeError', 'NameError', 'SyntaxError', 'ImportError'))), '')
        return name, 'caught' if r.returncode else 'SURVIVED', why[:110]


def main():
    import json
    PAIRS.update(json.loads((Path(__file__).parent / 'mutants.json').read_text()))
    chosen = [m for m in MUTANTS if not sys.argv[1:] or sys.argv[1] in m[0]]        # optional: part of a name
    with ThreadPoolExecutor(3) as pool: rows = list(pool.map(one, chosen))
    for r in rows: print(f'{r[1]:10} {r[0]:45} {r[2]}')
    print(sum(r[1] == 'caught' for r in rows), 'of', len(rows), 'caught'); return all(r[1] == 'caught' for r in rows)


if __name__ == '__main__': sys.exit(not main())

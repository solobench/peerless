"""Harm challenge, written AFTER the first frozen run because the frozen counterexamples never hurt the learned rule.

These cases are built on purpose so that putting the questioned code first pushes out a decisive setting that the
incumbent delivers. They are exposed, so they support no claim of improvement. They show harm, narrowing and what
stays unsolved. Usage: python tools/learning/challenge.py
"""
import json, tempfile
from pathlib import Path

import run as runner
import truth
from cases import guides



def case(id, setting, decisive, names_it, ext='py'):
    """A settings file decides. The learned rule makes the questioned code the part both reviewers share, and when that
    code is long the setting reaches only one of them."""
    code = (f'RULES = "{setting}"\n\n' if names_it else 'from registry import active\n\n') + '\n'.join(
        f'def {"step" if i % 3 else "allowance"}{f"_{i:02}" if i else ""}(x, y):\n    return x * {i + 1} <= y + {i * 13}\n' for i in range(45))
    return dict(id=id, split='challenge', family=id, files={
        f'allowance.{ext}': code,
        setting: decisive + '\nallowance: member storage policy enforces and promises the daily upload megabytes\nfunction: allowance\n',
        **guides(10, 5, 'This page explains how the daily upload allowance in megabytes works, what the storage policy promises a member and how the function enforces it. ', 'pages')},
        task='Ask both to review whether the allowance function enforces the daily upload megabytes that the member storage policy promises.',
        needs={'setting': [(setting, decisive)]})


CASES = [case('named-setting', 'conf/table.yaml', 'daily upload megabytes: 50', True),
         case('named-setting-unseen', 'deploy/limits.toml', 'daily_upload_megabytes = 75', True, 'js'),
         case('unnamed-setting', 'conf/regions.yaml', 'daily upload megabytes: 20', False)]

# The replacement rule, smallest first, has its own victim: one long page that decides and that the incumbent ranks first.
_LONG = 'The storage policy promises a member a daily upload allowance, and the function enforces it in megabytes as listed in this table for plan '
CASES.append(dict(id='long-decisive-page', split='challenge', family='long-decisive-page', task=CASES[0]['task'], needs={'page': [('book/plans.md', _LONG + '00 with 50 daily upload megabytes')]},
                  files={'allowance.py': 'def allowance(x, y):\n    return x <= y\n', 'book/plans.md': '\n'.join(_LONG + f'{i:02} with {50 + i} daily upload megabytes' for i in range(26)) + '\n',
                         **guides(16, 4, 'This page explains how the daily upload allowance in megabytes works, what the storage policy promises a member and how the function enforces it. ', 'pages')}))


def main():
    import cases
    from peerless.engine import Store
    from peerless.learning import Book, Planner
    by = {c['id']: c for c in CASES} | {c['id']: c for c in cases.CASES}; table = {}
    with tempfile.TemporaryDirectory() as t:
        t = Path(t).resolve(); folder = t / 'project'
        book = lambda: Book(Store(t / 'state'), folder)
        def teach(i): runner.empty(folder); truth.write(by[i], folder); e = book().observe(by[i]['task'], runner.specs(by[i]), 'owner_correction'); return e, book().cycle()
        def measure(name, rule):
            table[name] = dict(rule=rule, **{})
            for i in [c['id'] for c in CASES] + ['transfer-refund-js', 'transfer-retry-go']:
                f = t / 'run' / name / i; f.mkdir(parents=True); truth.write(by[i], f)
                table[name][i] = next(iter(truth.score(by[i], truth.deliver(f, by[i]['task'], Planner(rule) if rule else None)).values()))
        measure('incumbent', None)
        teach(runner.FEEDBACK); first = book().current(); measure('learned', first['rule'])
        e, c = teach('named-setting'); now = book().current(); measure('after harm 1', now and now['rule']); table['after harm 1']['harm reported'] = [x['harm'] for x in e]
        e, c = teach('unnamed-setting'); now = book().current(); measure('after harm 2', now and now['rule']); table['after harm 2']['harm reported'] = [x['harm'] for x in e]
        e, c = teach('long-decisive-page'); now = book().current(); measure('after harm 3', now and now['rule']); table['after harm 3']['harm reported'] = [x['harm'] for x in e]
        table['after harm 3'].update(decision=c['decision'], why=c.get('why', ''), considered=[dict(rule=x['rule']['action'], unless=x['rule']['unless'], covered=f"{x['covered']}/{x['of']}", rejected=x['rejected']) for x in c['candidates']])
        if now: book().rollback(); measure('rolled back', book().planner().rule)
    print(json.dumps(table, indent=1)); return table


if __name__ == '__main__': main()

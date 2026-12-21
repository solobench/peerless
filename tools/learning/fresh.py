"""Transfer cases written after the learner was finished and run once. Same author, so unseen by the learner, not blind.

Usage: python tools/learning/fresh.py    (prints the incumbent and the rule learned from the original incident)
"""
import json, tempfile
from pathlib import Path

import run as runner
import truth
from cases import CASES as KNOWN, guides

CASES = [
    dict(id='fresh-rust-battery', split='fresh', family='rust-battery', task='Ask both to assess whether the drone may still take off when depleted reports the battery percentage the pilot handbook gives for a cold morning.',
         files={'src/battery.rs': 'pub fn depleted(level: u8) -> bool {\n    level <= 20\n}\n', 'tests/battery_test.rs': 'use drone::battery::depleted;\n\n#[test]\nfn still_flies_at_twenty() {\n    assert!(!depleted(20));\n}\n',
                **guides(10, 6, 'The pilot handbook says when a drone may take off on a cold morning, which battery percentage the pilot reads first, and when the flight is still safe. ', 'handbook', 'adoc')},
         needs={'battery': [('src/battery.rs', 'level <= 20'), ('tests/battery_test.rs', 'assert!(!depleted(20));')]}),
    dict(id='fresh-java-seats', split='fresh', family='java-seats', task='Ask both to check for a risk in how overbooked compares the seats a theatre sells for an evening with the seats the hall plan gives the usher.',
         files={'src/main/java/Hall.java': 'class Hall {\n    static boolean overbooked(int sold, int seats) {\n        return sold >= seats;\n    }\n}\n',
                'src/test/java/HallTest.java': 'class HallTest {\n    @Test void fullHallIsFine() {\n        assertFalse(Hall.overbooked(100, 100));\n    }\n}\n',
                **guides(11, 6, 'The hall plan tells the usher how many seats the theatre sells for an evening, where a guest sits and which risk the house manager compares first. ', 'plan', 'txt')},
         needs={'seats': [('src/main/java/Hall.java', 'return sold >= seats;'), ('src/test/java/HallTest.java', 'assertFalse(Hall.overbooked(100, 100));')]}),
    dict(id='fresh-contract-in-page', split='fresh', family='page-decides', task='Ask both to review whether the greenhouse water function gives a fern the amount of water that the gardener notebook lists for a dry week.',
         files={'greenhouse.py': 'def water(plant):\n    return {"fern": 2}[plant]\n', 'notebook/a_fern.md': 'In a dry week the gardener gives a fern 5 litres of water in the greenhouse, as the notebook lists the amount here.\n',
                **guides(9, 6, 'The gardener notebook lists the amount of water for a plant in the greenhouse in a dry week and explains why a fern likes shade. ', 'notebook', 'md')},
         needs={'amount': [('greenhouse.py', 'return {"fern": 2}[plant]'), ('notebook/a_fern.md', 'In a dry week the gardener gives a fern 5 litres of water in the greenhouse, as the notebook lists the amount here.')]}),
]


def main():
    from peerless.engine import Store
    from peerless.learning import Book, Planner
    by = {c['id']: c for c in KNOWN}; out = {}
    with tempfile.TemporaryDirectory() as t:
        t = Path(t).resolve(); folder = t / 'project'; runner.empty(folder); c = by[runner.FEEDBACK]; truth.write(c, folder); b = Book(Store(t / 'state'), folder)
        b.observe(c['task'], runner.specs(c), 'owner_correction'); b.cycle(); rule = b.current()['rule']
        for c in CASES:
            f = t / c['id']; f.mkdir(); truth.write(c, f)
            out[c['id']] = {name: next(iter(truth.score(c, truth.deliver(f, c['task'], p)).values())) for name, p in (('incumbent', None), ('learned', Planner(rule)))}
    print(json.dumps(dict(rule=rule, results=out), indent=1))


if __name__ == '__main__': main()

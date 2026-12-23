"""The command list, grouped by what a person wants to do. tests/test_help.py keeps it complete."""
from . import __version__

START = [('talk', 'Ask the other assistants, let them discuss, or let one read long files'), ('review', 'Have a change reviewed. Shows what would be sent first'), ('status', 'Is exactly what I staged reviewed and checked?'), ('resume', 'Continue a task, also one another assistant started')]
DAILY = [('talk', 'ask the others, let them discuss, or let one read long files'), ('test', 'run your tests on exactly what is staged'), ('review', 'ask another assistant. Shows first what would be sent'), ('status', 'where it stands and the next step'), ('findings', 'what was reported and whether it still applies'), ('recheck', 'is an earlier finding really gone?'), ('check', 'the same as an exit code, for a commit hook or script'),
         ('settle', 'turn a disagreement into one test'), ('live', 'watch the task in a local page'), ('resume', 'continue a task, also from another assistant'), ('setup', 'which assistants are ready, and how to sign in'), ('demo', 'offline example, no account'), ('update', 'how to get the newest version')]
GROUPS = [
    ('Check a change, local', [('status', 'where it stands and the next step'), ('check', 'the same as an exit code, for a commit hook or script'), ('test', 'run a command on a private copy of the staged files'), ('trace', 'which proof each requirement has'), ('receipt', 'export the result without your code, or verify one')]),
    ('Ask another assistant', [('review', 'independent review of the staged or working files'), ('recheck', 'is an earlier finding really gone?'), ('challenge', 'have one claim checked by someone else'), ('talk', 'ask, discuss, or have long files read for you'), ('ask', 'a question about this folder, answered as a review'), ('preview', 'what a question would send, without sending it'), ('followup', 'continue an earlier review'), ('options', 'compare ways to review before spending a call')]),
    ('Work through findings', [('findings', 'what was reported and whether it still applies'), ('decide', 'set a finding aside, reopen it or join two'), ('settle', 'turn a disagreement into one test'), ('fixes', 'split problems into fixes, then test them together'), ('waive', 'accept this version without the missing review')]),
    ('Plan and build', [('plan', 'write, review and approve a plan'), ('build', 'let another assistant build in a private copy'), ('branch', 'a private alternative of one version'), ('compare', 'the same checks on each alternative'), ('visual', 'compare pictures or film frames')]),
    ('Follow and hand over', [('live', 'watch the task in a local page or as text'), ('replay', 'play back what was recorded'), ('tasks', 'list, switch, label, close or delete tasks'), ('note', 'a private note for your own assistant'), ('handoff', 'offer this task to another assistant'), ('resume', 'continue a task here'), ('stop', 'stop what is running, keep what arrived')]),
    ('Set up', [('demo', 'offline example, no account'), ('setup', 'which assistants are ready, your preferences'), ('limits', 'what Peerless may do here and which rule wins'), ('allow', 'let reviews read a path withheld by its name'), ('adapter', 'add another local program as a reviewer'), ('support', 'a report you can read before sharing it'), ('install', 'connect the assistants on this computer'), ('rollback', 'return to the version before'), ('update', 'how to get the newest version'), ('uninstall', 'remove the connections. --delete-data removes everything')]),
    ('Details', [('result', 'the full answer of one review'), ('history', 'earlier reviews of this folder'), ('cancel', 'cancel one review'), ('export', 'save one review as a file'), ('forget', 'delete the records of this folder'), ('usage', 'measured use per assistant'), ('savings', 'tokens sent, compared with the whole changed files'), ('allowance', 'your own limits per assistant'), ('models', 'models the installed programs offer'), ('route', 'which model a task would use'), ('config', 'the settings in effect'), ('doctor', 'technical readiness report'), ('evidence', 'list, find and read what a review may see'), ('project', 'notes and state of this folder'), ('learn', 'experiment, off. Never changes a review'), ('upgrade', 'switch to another installed version')]),
]


def short():
    return '\n'.join([f'Peerless {__version__}', ''] + [f'  peerless {v:8} {t}' for v, t in START] + ['', 'Try it without an account: peerless demo', 'Everything else: peerless help'])


def daily():
    out = [f'Peerless {__version__}. Your tests run on exactly what Git will commit, and another AI can review it.', 'Nothing is sent unless you confirm it or pass --yes.', '']
    return '\n'.join(out + [f'  peerless {v:9} {t}' for v, t in DAILY] + ['', 'Options of one command: peerless COMMAND --help', 'Every command: peerless help --all'])


def full():
    out = [f'Peerless {__version__}. Your coding assistants review, plan and build with each other.', 'Nothing is sent unless you confirm it or pass --yes.']
    for title, rows in GROUPS: out += ['', title] + [f'  {v:10} {t}' for v, t in rows]
    return '\n'.join(out + ['', 'Options of one command: peerless COMMAND --help. Most commands also print --json.', 'Exit codes of check: 0 verified, 1 not available, 2 wrong use, 3 older version reviewed,', '4 not finished, 5 changes requested, 6 waived by you, 8 nothing staged.'])

"""Terminal commands for comparing, settling, combining, previewing, pictures, receipts, adapters and setup."""
import json
from pathlib import Path
from . import adapters, builds, decision, experiments, options, pixels, ready, receipt, show
from .evidence import PROVIDERS, Refused
from .journal import Journal

VERBS = ('branch', 'compare', 'settle', 'fixes', 'options', 'visual', 'receipt', 'adapter', 'setup', 'limits', 'support')


def add(sub, cmd, scope, people):
    where = lambda x: x.add_argument('--root', dest='root', default='.')
    x = cmd('branch', 'Make a private alternative of one version and change one thing in it', False); x.add_argument('name'); x.add_argument('--from', dest='letter', default='', metavar='VERSION', help='an earlier version such as B, or a build ID'); x.add_argument('--patch', default='', metavar='FILE'); x.add_argument('--note', default='', help='what is different and why'); where(x); scope(x); x.set_defaults(scope='working')
    x = cmd('compare', 'Run the same checks on the unchanged version and on each alternative', False); x.add_argument('ids', nargs='+', metavar='ID'); x.add_argument('--check', dest='commands', action='append', default=[]); where(x)
    x = cmd('settle', 'Turn a disputed finding into one test', False); x.add_argument('id'); x.add_argument('command', nargs='?', default=''); x.add_argument('--test', default='', metavar='FILE', help='a test file to copy in for this run'); x.add_argument('--against', action='append', default=[], metavar='BUILD'); x.add_argument('--keep', default='', metavar='PATH', help='offer the test as a private change for this path'); where(x); scope(x)
    x = cmd('fixes', 'Split open problems into separate fixes, then test them together', False); x.add_argument('action', nargs='?', default='list', choices=['list', 'start', 'combine']); x.add_argument('ids', nargs='*', metavar='BUILD'); x.add_argument('--builder', default=''); x.add_argument('--check', dest='commands', action='append', default=[]); x.add_argument('--yes', action='store_true'); where(x); scope(x); people(x)
    x = cmd('options', 'Compare ways to review this change before spending a call'); x.add_argument('--with', dest='reviewers', default=''); x.add_argument('--max-calls', type=int, default=0); scope(x)
    x = cmd('visual', 'Compare pictures or film frames', False); x.add_argument('action', choices=['compare', 'clipped', 'claim', 'status']); x.add_argument('files', nargs='*'); x.add_argument('--box', default='', metavar='X,Y,W,H'); x.add_argument('--text', default=''); x.add_argument('--requirement', default=''); x.add_argument('--out', default='', metavar='PNG'); where(x)
    x = cmd('receipt', 'Export a result without your code, or check whether a commit is the reviewed version', False); x.add_argument('action', choices=['export', 'verify', 'show', 'revoke', 'import']); x.add_argument('file', nargs='?', default=''); x.add_argument('--commit', default=''); x.add_argument('--out', default=''); x.add_argument('--markdown', action='store_true'); x.add_argument('--paths', action='store_true', help='include file names'); x.add_argument('--ci', action='store_true', help='do not open the local record, for automation'); where(x); scope(x)
    x = cmd('adapter', 'Add another local program as a reviewer', False); x.add_argument('action', nargs='?', default='list', choices=['list', 'add', 'remove', 'show', 'ask']); x.add_argument('name', nargs='?', default=''); x.add_argument('command', nargs='?', default=''); x.add_argument('--can', action='append', default=[]); x.add_argument('--timeout', type=int, default=120); where(x); scope(x)
    x = cmd('setup', 'Show which assistants are ready and set preferences', False); x.add_argument('--probe', action='append', default=[], metavar='NAME', help='ask that program for its sign-in state. This may contact its provider'); x.add_argument('--reviewers', default=None, metavar='NAMES'); x.add_argument('--author', default=None); x.add_argument('--wait', type=int, default=None, metavar='SECONDS', help='longest wait for one answer, 30 to 900, 0 for the standard'); x.add_argument('--history', choices=['on', 'off'], default=None)
    x = cmd('limits', 'Show what Peerless may do here and which rule wins'); x = cmd('support', 'A report you can read before you share it')


def handle(args, store, root, emit, seats, ids, wait, confirm):
    from .commands import host, who
    caller = host() or 'claude'; v = args.verb; log = lambda: Journal(store, root, caller)
    if v == 'branch':
        m = experiments.branch(store, root, caller, args.name, args.scope, '' if args.letter.startswith('B-') else args.letter, args.patch, args.letter if args.letter.startswith('B-') else '', args.note, args.run); path = builds.home(store, log().project, m['id']) / 'work'; emit(args, m | dict(path=str(path)), f"{m['id']}  {m['name']}, from {m['origin']}\nEdit the private copy: {path}\nNext  peerless compare {m['id']} OTHER --check \"command\""); return 0
    if v == 'compare':
        d = experiments.compare(store, root, caller, args.ids, args.commands); lines = [f"Same for all: {', '.join(d['constant'])}", f"Differs: {', '.join(d['differs']) or 'nothing'}", '']
        for r in d['rows']: lines.append(f"{r['id']:11} {r['name'][:26]:26} " + ', '.join(f"{c['name'][:40]}: {c['outcome']}" for c in r['checks']))
        bad = [(r, c) for r in d['rows'][1:] for c in r['checks'] if c['outcome'] == 'failed'][:2]; lines += [''] + [show.wrap(f"{r['id']} fails: {c['tail'].splitlines()[-1] if c['tail'] else ''}", '  ', None, '') for r, c in bad] + ['Told apart by: ' + (', '.join(d['told_apart_by']) or 'nothing yet. Add a check for the exact case in question'), d['note']]; emit(args, d, '\n'.join(lines)); return 0
    if v == 'settle':
        if not args.command:
            p = experiments.predictions(store, root, caller, args.id, args.scope, args.run); f = p['finding']; emit(args, p, '\n'.join([f"{f['id']} {f['issue']}"] + ([p['for_you']] if p['taste'] else [p['question'], f"If the claim is right: {p['if_right']}", f"If it is wrong: {p['if_wrong']}", f"Smallest test: {p['smallest_test']}", f'Next  peerless settle {args.id} "command" --test FILE --against BUILD']))); return 0
        d = experiments.settle(store, root, caller, args.id, args.command, args.test, args.against, args.scope, args.run)
        if args.keep and args.test and d['result'] != 'not settled': m = experiments.keep_test(store, root, caller, args.id, args.test, args.keep, run=args.run); d['kept_as'] = m['id']
        emit(args, d, '\n'.join([f"{d['result'].upper()}  {d.get('why', d.get('for_you', ''))}"] + [f"  {r['where']}: {r['outcome']}" for r in d['rows']] + ([f"{decision.join(decision.name(p) for p in d['correct_minority'])} was right although others approved."] if d.get('correct_minority') else []) + ([f"The test is kept in {d['kept_as']}. Next  peerless build inspect {d['kept_as']}"] if d.get('kept_as') else []))); return 0
    if v == 'fixes': return fixes(args, store, root, emit, ids, wait, confirm, caller)
    if v == 'options':
        _, chosen = seats(args); d = options.options(store, root, caller, [p for p in chosen if p in PROVIDERS] or [p for p in PROVIDERS if p != caller], args.scope, args.run, args.max_calls); emit(args, d, options.text(d)); return 0
    if v == 'visual':
        if args.action == 'status': d = pixels.standing(store, root, caller, args.run); emit(args, d, '\n'.join(f"{x['state']:13} {x['about']}: {x['text']}" for x in d) or 'No statements about pictures yet.'); return 0
        if args.action == 'compare':
            if len(args.files) != 2: raise Refused('name two pictures')
            d = pixels.compare(store, root, caller, *args.files, args.requirement, args.run, args.out); emit(args, d, '\n'.join([d['says'].capitalize() + (f", {d['changed']:.2%} of the pixels" if d['same_size'] else ', the sizes are different')] + [f"  region at {b['x']},{b['y']} size {b['width']}x{b['height']}" for b in d['regions'][:8]] + ['This does not say ' + ' or '.join(d['does_not_say']) + '.'])); return 0
        if len(args.files) != 1: raise Refused('name one picture')
        if args.action == 'clipped':
            try: box = [int(x) for x in args.box.split(',')]; x, y, w, h = box
            except ValueError: raise Refused('give the region as --box X,Y,WIDTH,HEIGHT') from None
            d = pixels.clipped(root, store.settings(root), args.files[0], box)
            if d['broken']: pixels.claim(store, root, caller, args.files[0], f"Content touches the {' and '.join(d['sides'])} edge of the region {args.box}", 'verified', args.requirement, True, args.run)
            emit(args, d, f"{d['evidence'].capitalize()}" + (f": cut off at the {' and '.join(d['sides'])}" if d['broken'] else '')); return 5 if d['broken'] else 0
        d = pixels.claim(store, root, caller, args.files[0], args.text, 'suspected', args.requirement, False, args.run); emit(args, d, 'Noted as a suspicion for exactly this picture.'); return 0
    if v == 'receipt':
        if args.action == 'export':
            r = receipt.export(store, root, caller, args.scope, args.run, args.paths); text = receipt.markdown(r) if args.markdown else json.dumps(r, ensure_ascii=False, indent=2) + '\n'
            if args.out:
                if Path(args.out).exists(): raise Refused('that file already exists')
                Path(args.out).write_text(text); emit(args, dict(written=args.out, receipt=r['id']), f"Wrote {args.out}, receipt {r['id']}. It contains no code{'' if args.paths else ' and no file names'}."); return 0
            print(text, end=''); return 0
        if not args.file: raise Refused('name the receipt file')
        if args.action == 'show': emit(args, receipt.load(args.file), receipt.markdown(receipt.load(args.file))); return 0
        if args.action == 'revoke': d = receipt.revoke(store, root, caller, args.file); emit(args, d, 'Withdrawn. Copies elsewhere still exist, but this computer no longer accepts it.'); return 0
        if args.action == 'import': d = receipt.imported(store, root, caller, args.file, args.run); emit(args, d, 'Kept as advice. It approves nothing.'); return 0
        d = receipt.verify(root, args.file, args.commit, None if args.ci else store, caller); emit(args, d, '\n'.join([f"{d['result'].replace('_', ' ').upper()}  the code is {dict(match='exactly the reviewed version').get(d['content'], d['content'])}", f"  compared with {d['compared_with']}", f"  receipt says: {d['claims'].replace('_', ' ')}" + (' (simulated example)' if d['simulated'] else ''), f"  origin: {d['origin']}"] + (['  the file was altered after it was made'] if d['altered'] else []) + ['  ' + d['gate']])); return d['exit']
    if v == 'adapter':
        if args.action == 'list': rows = [adapters.describe(n) for n in [*adapters.BUILT_IN, *adapters.registry()]]; emit(args, rows, '\n'.join(f"{r['name']:13} " + ', '.join(f"{k}{'' if r[k] is True else ': no' if not r[k] else ': ' + r[k]}" for k in adapters.CAPABILITIES) for r in rows)); return 0
        if args.action == 'add': d = adapters.add(args.name, args.command, args.can, root); emit(args, d, f"Added {args.name}. It may read its packet and answer. It has no network and no access to your files.\nNext  peerless adapter ask {args.name}"); return 0
        if args.action == 'remove': emit(args, adapters.remove(args.name), f'Removed {args.name}. A running request is stopped.'); return 0
        if args.action == 'show': d = adapters.describe(args.name); emit(args, d, '\n'.join(f'{k}: {x}' for k, x in d.items())); return 0
        from . import track
        r = adapters.review(store, root, caller, args.name, args.scope, run=args.run, timeout=args.timeout); d = track.standing(store, root, caller, args.scope, args.run); emit(args, r | dict(standing=d), f"{decision.name(args.name)}: {r['status']}\n\n" + show.standing(d)); return 0 if r['status'] == 'ok' else 1
    if v == 'setup': d = ready.setup(store, who(','.join(args.probe)) if args.probe else (), who(args.reviewers) if args.reviewers else [] if args.reviewers == '' else None, who(args.author)[0] if args.author else '' if args.author == '' else None, None if args.history is None else args.history == 'on', args.wait); emit(args, d, ready.text(d)); return 0
    if v == 'limits': d = ready.limits(store, root); emit(args, d, '\n'.join(['Which rule wins, strictest first:'] + [f'  {n}. {x}' for n, x in enumerate(d['order'], 1)] + ['Now:'] + [f"  {k.replace('_', ' ')}: {', '.join(map(str, x)) if isinstance(x, list) else x}" for k, x in d['now'].items()] + ['Never:'] + [f'  {x}' for x in d['never']])); return 0
    d = ready.support(store, root, caller); emit(args, d, json.dumps(d, indent=2)); return 0


def fixes(args, store, root, emit, ids, wait, confirm, caller):
    from . import work
    from .commands import who
    if args.action == 'combine':
        d = experiments.combine(store, root, caller, args.ids, args.commands); lines = [d['state'].upper()]
        if d['state'] == 'conflict': lines.append('Both change the same lines in ' + ', '.join(d['files']))
        else: lines += [f"  {k} alone: " + ', '.join(f"{c['name'][:40]} {c['outcome']}" for c in x) for k, x in d['alone'].items()] + ['  together: ' + ', '.join(f"{c['name'][:40]} {c['outcome']}" for c in d['combined'])] + ([f"  These two do not work together: {' and '.join(d['interacting'])}"] if d['interacting'] else [])
        emit(args, d, '\n'.join(lines + ['Next  ' + d['next']])); return 0 if d['state'] == 'works together' else 5
    q = experiments.queue(store, root, caller, args.scope, args.run)
    if args.action == 'list': emit(args, q, '\n'.join(f"{x['number']}. {', '.join(f['id'] for f in x['findings'])}  files: {', '.join(x['files'])}" for x in q) + f"\n{len(q)} separate {'fix' if len(q) == 1 else 'fixes'}. Problems in files that depend on each other stay together.\nNext  peerless fixes start --builder codex"); return 0
    builders = who(args.builder) if args.builder else []
    if not builders or caller in builders: raise Refused('name builders other than the coordinating assistant, for example --builder codex,gemini')
    if not args.yes and not confirm(f'Start {len(q)} separate builds? Each is at least one call. [y/N]'): emit(args, dict(builds=len(q), network_calls=0), 'Nothing has been sent. Repeat with --yes'); return 0
    made = []; project = Journal(store, root, caller).project
    for n, x in enumerate(q): made += builds.create(store, root, caller, 'Fix only this problem: ' + ' Also: '.join(f"{f['issue']} ({f['path']}:{f['line']})" for f in x['findings']), [builders[n % len(builders)]], x['files'], args.scope, args.commands, label=args.run)
    for m in made: work.dispatch(store, root, caller, project, m, args, ids, wait)
    return work.overview(args, store, root, caller, project, [m['id'] for m in made], emit)

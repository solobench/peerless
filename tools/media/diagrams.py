"""Draws the cover, the features, the flow chart and the token chart of the README: python3 tools/media/diagrams.py

The token numbers are read from docs/capabilities.md, so a new measurement changes the picture too.
"""
import math, re
from html import escape as e
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / 'docs/media'
INK, SOFT, LINE = '#f4f1fb', '#b4aecb', '#ffffff24'
MINT, VIOLET, AMBER, RED = '#5fe0b7', '#a58bff', '#ff9d6c', '#ff8f8f'
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"; MONO = 'ui-monospace,SFMono-Regular,Menlo,Consolas,monospace'


def text(x, y, s, size=20, color=INK, weight=400, font=SANS, anchor='start'):
    return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{e(s)}</text>'


def waves(w, h, base, n=16):
    out = []
    for i in range(n):
        d = ' '.join(f'{"M" if x == 0 else "L"}{x} {base + 46 * math.sin(x / w * 5.4 + i * .11) + 26 * math.sin(x / w * 11 - i * .07) + i * 5:.1f}' for x in range(0, w + 1, 20))
        out.append(f'<path d="{d}" fill="none" stroke="url(#wave)" stroke-width="1.4" opacity="{.42 - i * .021:.2f}"/>')
    return ''.join(out)


def page(w, h, title, body, base):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{e(title)}"><title>{e(title)}</title><defs>'
            f'<linearGradient id="wave"><stop offset="0" stop-color="{AMBER}"/><stop offset=".45" stop-color="{MINT}"/><stop offset="1" stop-color="{VIOLET}"/></linearGradient>'
            '<radialGradient id="glow" cx=".85" cy="0" r="1"><stop offset="0" stop-color="#33246b"/><stop offset=".6" stop-color="#0d0b16"/><stop offset="1" stop-color="#0a0911"/></radialGradient>'
            f'<marker id="tip" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M1 1 9 5 1 9" fill="none" stroke="{SOFT}" stroke-width="1.8"/></marker>'
            f'<clipPath id="all"><rect width="{w}" height="{h}" rx="26"/></clipPath></defs><g clip-path="url(#all)"><rect width="{w}" height="{h}" fill="url(#glow)"/>{waves(w, h, base)}{body}</g></svg>\n')


def box(x, y, w, h, tint): return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="20" fill="#14111f" fill-opacity=".94"/><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="20" fill="{tint}" fill-opacity=".09" stroke="{tint}" stroke-opacity=".5" stroke-width="1.5"/>'


def arrow(d): return f'<path d="{d}" fill="none" stroke="{SOFT}" stroke-width="2.4" marker-end="url(#tip)"/>'


STEPS = [('1', 'You stage a change', ['git add'], ['The exact version', 'Git will commit'], AMBER),
         ('2', 'Your tests run on it', ['peerless test'], ['In a private copy, offline', 'Uses 0 tokens'], MINT),
         ('3', 'Only the relevant part', ['peerless review'], ['Changed lines and the code', 'that uses them'], VIOLET),
         ('4', 'A fresh AI reviews it', [], ['You choose who. Each one', 'answers alone first'], VIOLET),
         ('5', 'One clear answer', ['peerless check'], ['For exactly this version,', 'never for an older one'], MINT)]


def step(x, y, w, h, s):
    n, title, code, lines, tint = s; out = [box(x, y, w, h, tint), f'<circle cx="{x + 38}" cy="{y + 42}" r="17" fill="{tint}"/>', text(x + 38, y + 49, n, 19, '#0d0b16', 700, anchor='middle'), text(x + 66, y + 50, title, 22, INK, 650)]
    top = y + 92
    if code: out.append(text(x + 24, top, code[0], 20, tint, 500, MONO)); top += 34
    else:
        for i, (name, c) in enumerate((('Claude Code', AMBER), ('Codex', MINT), ('Gemini', VIOLET))):
            left = x + 22 + (0, 130, 212)[i]; wide = (122, 74, 82)[i]
            out.append(f'<rect x="{left}" y="{top - 24}" width="{wide}" height="36" rx="18" fill="{c}" fill-opacity=".16" stroke="{c}" stroke-opacity=".7"/>' + text(left + wide / 2, top + 1, name, 18, INK, 550, anchor='middle'))
        top += 48
    return ''.join(out + [text(x + 24, top + i * 27, l, 20, SOFT) for i, l in enumerate(lines)])


def end(x, y, w, h):
    half = (h - 16) / 2
    bug = box(x, y, w, half, RED) + text(x + 24, y + half / 2 + 7, '✕  Bug: fix and go again', 21, RED, 650)
    return bug + box(x, y + half + 16, w, half, MINT) + text(x + 24, y + half * 1.5 + 23, '✓  Good: git commit', 21, MINT, 650)


def flow():
    name = 'How Peerless works: you stage a change, your tests run on exactly that version, the relevant lines go to a fresh AI, and you get one answer. If there is a bug, you fix it and go again.'
    W, H, y1, y2 = 340, 186, 112, 362; x = [48, 430, 812]
    body = text(48, 68, 'How it works', 34, INK, 680) + ''.join(step(x[i], y1, W, H, STEPS[i]) for i in range(3)) + step(x[2], y2, W, H, STEPS[3]) + step(x[1], y2, W, H, STEPS[4]) + end(x[0], y2, W, H)
    body += arrow(f'M{x[0] + W + 6} {y1 + 93} H{x[1] - 8}') + arrow(f'M{x[1] + W + 6} {y1 + 93} H{x[2] - 8}') + arrow(f'M{x[2] + 170} {y1 + H + 6} V{y2 - 8}') + arrow(f'M{x[2] - 6} {y2 + 93} H{x[1] + W + 8}') + arrow(f'M{x[1] - 6} {y2 + 93} H{x[0] + W + 8}') + arrow(f'M{x[0] + 170} {y2 - 6} V{y1 + H + 8}')
    (OUT / 'flow.svg').write_text(page(1200, 596, name, body, 470))
    P, w, gap = 40, 480, 34; y = 104; body = text(P, 62, 'How it works', 34, INK, 680)
    for i, s in enumerate(STEPS): body += step(P, y, w, 176, s) + arrow(f'M280 {y + 182} V{y + 176 + gap - 6}'); y += 176 + gap
    body += end(P, y, w, 150)
    (OUT / 'flow-phone.svg').write_text(page(560, y + 190, name, body, y - 60))


def tokens():
    rows = re.findall(r'^\| (.+?) \| ([\d,]+) \| ([\d,]+) \|$', (ROOT / 'docs/capabilities.md').read_text(), re.M); rows = [(n, int(a.replace(',', '')), int(b.replace(',', ''))) for n, a, b in rows][:3]; big = max(a for _, a, _ in rows); best = max(round(100 - 100 * b / a) for _, a, b in rows)
    name = f'Tokens for each reviewer, estimated: up to {best} % fewer than the whole changed files. ' + ' '.join(f'{n}: {a:,} for the whole files, {b:,} with Peerless.' for n, a, b in rows)
    for file, W, P, size in (('tokens.svg', 1200, 48, 21), ('tokens-phone.svg', 560, 40, 20)):
        body = text(P, 74, f'Up to {best}% fewer tokens', 38 if W > 900 else 36, INK, 700) + text(P, 110, 'What each reviewer gets, compared with the whole changed files' if W > 900 else 'Per reviewer, against the whole files', 21, SOFT); y = 162; full = W - 2 * P - (190 if W > 900 else 96)
        for n, a, b in rows:
            body += text(P, y, n[0].upper() + n[1:], size + 1, INK, 600) + text(W - P, y, f'{round(100 - 100 * b / a)}% less', size + 1, MINT, 700, anchor='end')
            for k, (v, c, o) in enumerate(((a, '#8a83a6', .55), (b, 'url(#wave)', 1))):
                wide = max(8, full * v / big); body += f'<rect x="{P}" y="{y + 16 + k * 32}" width="{wide:.0f}" height="22" rx="7" fill="{c}" fill-opacity="{o}"/>' + text(P + wide + 12, y + 34 + k * 32, f'{v:,}' + ((' whole files', ' Peerless')[k] if W > 900 else ''), size - 2, (SOFT, INK)[k], (400, 650)[k])
            y += 122
        notes = ['Estimates, measured on changes in this repository. For small files Peerless can send more.'] if W > 900 else ['Grey: whole files. Color: Peerless.', 'Estimates from this repository.', 'Small files can take more.']
        for i, l in enumerate(notes): body += text(P, y + i * 26, l, 19, SOFT)
        (OUT / file).write_text(page(W, y + len(notes) * 26 + 14, name, body, y + 70))


MOVE = '<style>.drift{animation:d 14s ease-in-out infinite alternate}.beat{animation:b 3.2s ease-in-out infinite}@keyframes d{to{transform:translateX(-60px)}}@keyframes b{50%{opacity:.45}}@media (prefers-reduced-motion:reduce){.drift,.beat{animation:none}}</style>'


def screen(x, y, w, h, tint, label, lines, verdict, size):
    out = f'<rect class="beat" x="{x - 10}" y="{y - 10}" width="{w + 20}" height="{h + 20}" rx="32" fill="{tint}" opacity=".9" filter="url(#blur)"/><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="#0e0c17" stroke="{tint}" stroke-width="2"/>'
    out += ''.join(f'<circle cx="{x + 30 + i * 22}" cy="{y + 32}" r="6.5" fill="#ffffff" opacity=".22"/>' for i in range(3)) + text(x + w - 26, y + 39, label, size, SOFT, 500, anchor='end') + f'<path d="M{x} {y + 62}H{x + w}" stroke="{LINE}"/>'
    for i, (l, c) in enumerate(lines): out += text(x + 28, y + 104 + i * 36, l, size + 1, c, 400, MONO)
    return out + text(x + 28, y + h - 34, verdict, size * 2.1, tint, 750)


def hero():
    name = 'Green on your screen. Broken in your commit. The same test passes on the file you see and fails on the file Git will commit. Peerless catches it.'
    left = [('$ python3 -m unittest', INK), ('return now < expires', SOFT)]; right = [('$ peerless test', INK), ('return now <= expires', SOFT)]
    blur = '<defs><filter id="blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="26"/></filter></defs>' + MOVE
    drift = lambda w, h, base: f'<g class="drift">{waves(w + 120, h, base, 26)}</g>'
    body = blur + drift(1200, 760, 560) + text(600, 112, 'Green on your screen.', 78, MINT, 760, anchor='middle') + text(600, 202, 'Broken in your commit.', 78, RED, 760, anchor='middle')
    body += text(600, 258, 'You forgot one git add. Your AI said it was done. Peerless catches it.', 26, INK, 450, anchor='middle')
    body += screen(70, 318, 500, 270, MINT, 'What you see', left, '✓ Passed', 21) + screen(630, 318, 500, 270, RED, 'What Git commits', right, '✕ Failed', 21)
    body += text(600, 668, 'Then Claude Code, Codex or Gemini reviews exactly that version.', 25, INK, 600, anchor='middle') + text(600, 706, 'Free and open source, for Mac', 21, SOFT, anchor='middle')
    (OUT / 'cover.svg').write_text(page(1200, 750, name, body, 2000))
    body = blur + drift(560, 1080, 900)
    for i, (l, c) in enumerate((('Green on', MINT), ('your screen.', MINT), ('Broken in', RED), ('your commit.', RED))): body += text(280, 92 + i * 76, l, 72, c, 760, anchor='middle')
    for i, l in enumerate(('You forgot one git add. Your AI said', 'it was done. Peerless catches it.')): body += text(280, 384 + i * 36, l, 26, INK, 450, anchor='middle')
    body += screen(40, 468, 480, 244, MINT, 'What you see', left, '✓ Passed', 21) + screen(40, 752, 480, 244, RED, 'What Git commits', right, '✕ Failed', 21)
    for i, l in enumerate(('Then Claude Code, Codex or Gemini', 'reviews exactly that version.')): body += text(280, 1050 + i * 34, l, 25, INK, 600, anchor='middle')
    (OUT / 'cover-phone.svg').write_text(page(560, 1122, name, body, 2000))


CARDS = [('Check', AMBER, ['Test exactly what is staged', 'One clear status', 'Stop a bad commit with a Git hook', 'Proof for each requirement', 'A receipt without your code']),
         ('Review', VIOLET, ['One AI, or several independently', 'Is the bug really gone?', 'Have one claim double-checked', 'Two AIs disagree? One test decides', 'Ask another AI anything']),
         ('Build', MINT, ['Another AI builds in a private copy', 'Someone else inspects it', 'You approve the plan first', 'Same tests on every alternative', 'See what changed in a picture']),
         ('Work together', RED, ['Switch from Claude to Codex mid-task', 'It gets the open problems and next step', 'Watch it live on your Mac', 'Replay what happened', 'Undo a build that was applied'])]


def features():
    name = 'Everything Peerless can do. ' + ' '.join(f'{t}: {", ".join(r)}.' for t, _, r in CARDS)
    for file, cols, W, P in (('features.svg', 2, 1200, 48), ('features-phone.svg', 1, 560, 40)):
        gap = 28; w = (W - 2 * P - gap * (cols - 1)) / cols; h = 292; body = text(P, 74, 'One tool. Your whole AI team.' if cols == 2 else 'Your whole AI team.', 42, INK, 730)
        for i, (t, c, rows) in enumerate(CARDS):
            x = P + (i % cols) * (w + gap); y = 116 + (i // cols) * (h + gap)
            body += box(x, y, w, h, c) + text(x + 30, y + 58, t, 32, c, 720) + ''.join(f'<path d="M{x + 32} {y + 97 + k * 39}l5 6 10 -12" fill="none" stroke="{c}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>' + text(x + 62, y + 104 + k * 39, r, 22, INK, 450) for k, r in enumerate(rows))
        H = 116 + (len(CARDS) // cols) * (h + gap) + 20; (OUT / file).write_text(page(W, H, name, body, H - 90))


if __name__ == '__main__': hero(); features(); flow(); tokens()

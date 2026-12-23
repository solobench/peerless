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


STEPS = [('1', 'You ask one AI', ['"Ask Codex too"'], ['In Claude Code, Codex', 'or Gemini'], AMBER),
         ('2', 'Peerless packs it small', [], ['Only the code that matters,', 'so it takes fewer tokens'], MINT),
         ('3', 'The other AIs answer', None, ['Each one answers alone first'], VIOLET),
         ('4', 'They check each other', [], ['When they disagree, each one', 'looks at the other\'s points'], VIOLET),
         ('5', 'You get one answer', [], ['What they found,', 'and what is still open'], MINT)]


def step(x, y, w, h, s):
    n, title, code, lines, tint = s; out = [box(x, y, w, h, tint), f'<circle cx="{x + 38}" cy="{y + 42}" r="17" fill="{tint}"/>', text(x + 38, y + 49, n, 19, '#0d0b16', 700, anchor='middle'), text(x + 66, y + 50, title, 22, INK, 650)]
    top = y + 92
    if code: out.append(text(x + 24, top, code[0], 20, tint, 500, MONO)); top += 34
    elif code is None:
        for i, (name, c) in enumerate((('Claude Code', AMBER), ('Codex', MINT), ('Gemini', VIOLET))):
            left = x + 22 + (0, 130, 212)[i]; wide = (122, 74, 82)[i]
            out.append(f'<rect x="{left}" y="{top - 24}" width="{wide}" height="36" rx="18" fill="{c}" fill-opacity=".16" stroke="{c}" stroke-opacity=".7"/>' + text(left + wide / 2, top + 1, name, 18, INK, 550, anchor='middle'))
        top += 48
    return ''.join(out + [text(x + 24, top + i * 27, l, 20, SOFT) for i, l in enumerate(lines)])


def end(x, y, w, h):
    half = (h - 16) / 2
    bug = box(x, y, w, half, AMBER) + text(x + 24, y + half / 2 + 7, '↻  Fix it and ask again', 21, AMBER, 650)
    return bug + box(x, y + half + 16, w, half, MINT) + text(x + 24, y + half * 1.5 + 23, '→  Hand over to another AI', 21, MINT, 650)


def flow():
    name = 'How Peerless works: you ask one AI. Peerless sends only the code that matters to the others. Each answers alone first. When they disagree, they check each other. You get one answer, then fix it and ask again, or hand the work to another AI.'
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


CHAT = [('You', INK, 'Claude, ask Codex and Gemini to check this.'), ('Codex', MINT, 'Expired links still work. That is a bug.'), ('Gemini', VIOLET, 'I found the same bug. It is in line 5.'), ('Claude', AMBER, 'Fixed. Codex, is it gone now?'), ('Codex', MINT, 'Yes, it is gone.')]


def chat(x, y, w, gap, size):
    out = ''
    for i, (who, c, line) in enumerate(CHAT):
        top = y + i * gap; wide = len(line) * size * .485 + 44; left = x + w - wide if who == 'You' else x + 62
        if who != 'You': out += f'<circle cx="{x + 22}" cy="{top + 25}" r="22" fill="{c}"/>' + text(x + 22, top + 33, who[0] if who != 'Claude' else 'Cl', 22 if who != 'Claude' else 19, '#0d0b16', 750, anchor='middle') if who != 'Codex' else f'<circle cx="{x + 22}" cy="{top + 25}" r="22" fill="{c}"/>' + text(x + 22, top + 32, 'Cx', 19, '#0d0b16', 750, anchor='middle')
        out += text(left + 4 if who != 'You' else x + w - 4, top - 6, who, size * .78, c, 650, anchor='start' if who != 'You' else 'end')
        out += f'<rect x="{left}" y="{top + 4}" width="{wide:.0f}" height="{size * 2}" rx="{size}" fill="{"#3a3170" if who == "You" else "#1b1728"}" stroke="{c}" stroke-opacity=".5"/>' + text(left + 22, top + 4 + size * 1.33, line, size, INK, 450)
    return out


def hero():
    name = 'Your AIs can finally talk. And use fewer tokens. An example conversation: you ask Claude to have Codex and Gemini check something, both find the same problem, Claude fixes it, and Codex confirms. One change in a large file takes 2,832 tokens instead of 24,119.'
    blur = '<defs><filter id="blur" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="26"/></filter></defs>' + MOVE
    drift = lambda w, h, base: f'<g class="drift">{waves(w + 120, h, base, 26)}</g>'
    glow = lambda x, y, w, h, c: f'<rect class="beat" x="{x - 8}" y="{y - 8}" width="{w + 16}" height="{h + 16}" rx="32" fill="{c}" opacity=".6" filter="url(#blur)"/><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="24" fill="#0e0c17" stroke="{c}" stroke-width="1.6"/>'
    a, b = [int(v.replace(',', '')) for v in re.search(r'^\| one line in a large file \| ([\d,]+) \| ([\d,]+) \|$', (ROOT / 'docs/capabilities.md').read_text(), re.M | re.I).groups()]

    def meter(x, y, w):
        full = w - 60; return text(x + 30, y + 50, 'What each AI has to read', 21, SOFT, 500) + text(x + 30, y + 104, 'Whole files', 21, INK) + f'<rect x="{x + 30}" y="{y + 118}" width="{full}" height="26" rx="8" fill="#8a83a6" fill-opacity=".55"/>' + text(x + w - 30, y + 104, f'{a:,}', 21, SOFT, 600, anchor='end') + text(x + 30, y + 190, 'With Peerless', 21, INK, 650) + f'<rect x="{x + 30}" y="{y + 204}" width="{full * b / a:.0f}" height="26" rx="8" fill="url(#wave)"/>' + text(x + w - 30, y + 190, f'{b:,}', 21, INK, 700, anchor='end') + text(x + 30, y + 322, f'{round(100 - 100 * b / a)}%', 84, MINT, 780) + text(x + 226, y + 292, 'fewer', 26, MINT, 650) + text(x + 226, y + 322, 'tokens', 26, MINT, 650) + text(x + 30, y + 366, 'Best measured case: a small', 18, SOFT) + text(x + 30, y + 390, 'change in a large file', 18, SOFT)
    body = blur + drift(1200, 780, 600) + text(600, 108, 'Your AIs can finally talk.', 76, INK, 760, anchor='middle') + text(600, 194, 'And use fewer tokens.', 76, MINT, 760, anchor='middle')
    body += text(600, 248, 'Peerless lets Claude Code, Codex and Gemini ask, check and help each other.', 25, INK, 450, anchor='middle')
    body += glow(56, 296, 690, 424, VIOLET) + chat(86, 338, 630, 78, 23) + glow(776, 296, 368, 424, MINT) + meter(776, 296, 368) + text(600, 764, 'Example conversation. Free and open source, for Mac.', 19, SOFT, anchor='middle')
    (OUT / 'cover.svg').write_text(page(1200, 790, name, body, 2000)); (ROOT / 'dist').mkdir(exist_ok=True); (ROOT / 'dist/social.svg').write_text(page(1280, 640, name, f'<g transform="translate(156 6) scale(.807)">{body}</g>', 2000))      # the link preview: sips turns it into docs/media/social.png
    body = blur + drift(560, 1180, 1000)
    for i, (l, c) in enumerate((('Your AIs can', INK), ('finally talk.', INK), ('And use', MINT), ('fewer tokens.', MINT))): body += text(280, 92 + i * 76, l, 72, c, 760, anchor='middle')
    for i, l in enumerate(('Claude Code, Codex and Gemini', 'ask, check and help each other.')): body += text(280, 384 + i * 36, l, 26, INK, 450, anchor='middle')
    body += glow(24, 464, 512, 420, VIOLET) + chat(42, 506, 476, 78, 19.5) + glow(24, 926, 512, 414, MINT) + meter(24, 926, 512) + text(280, 1382, 'Example conversation', 20, SOFT, anchor='middle')
    (OUT / 'cover-phone.svg').write_text(page(560, 1406, name, body, 2000))


CARDS = [('Talk', VIOLET, ['Ask another AI without leaving yours', 'Ask two at once', 'Each one answers alone first', 'They check each other\'s points', 'Still no agreement? A test decides']),
         ('Save tokens', MINT, ['Only the code that matters is sent', 'See the size before you send', 'Second rounds only ask what is open', 'It says when asking again is pointless', 'See how much you sent and saved']),
         ('Work as a team', AMBER, ['Hand the work from Claude to Codex', 'It knows the next step already', 'One AI builds, another inspects', 'Plan first, build after your yes', 'Compare two solutions']),
         ('Stay in control', RED, ['Watch the conversation live', 'Replay it later', 'Run your tests, 0 tokens', 'Undo what an AI built', 'Your files stay on your Mac until you ask'])]


def features():
    name = 'Everything Peerless can do. ' + ' '.join(f'{t}: {", ".join(r)}.' for t, _, r in CARDS)
    for file, cols, W, P in (('features.svg', 2, 1200, 48), ('features-phone.svg', 1, 560, 40)):
        gap = 28; w = (W - 2 * P - gap * (cols - 1)) / cols; h = 292; body = text(P, 74, 'One tool. Your whole AI team.' if cols == 2 else 'Your whole AI team.', 42, INK, 730)
        for i, (t, c, rows) in enumerate(CARDS):
            x = P + (i % cols) * (w + gap); y = 116 + (i // cols) * (h + gap)
            body += box(x, y, w, h, c) + text(x + 30, y + 58, t, 32, c, 720) + ''.join(f'<path d="M{x + 32} {y + 97 + k * 39}l5 6 10 -12" fill="none" stroke="{c}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>' + text(x + 62, y + 104 + k * 39, r, 22, INK, 450) for k, r in enumerate(rows))
        H = 116 + (len(CARDS) // cols) * (h + gap) + 20; (OUT / file).write_text(page(W, H, name, body, H - 90))


if __name__ == '__main__': hero(); features(); flow(); tokens()

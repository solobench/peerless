"""Draws the pictures of the README: the cover, how it works, and the token chart. Black ink on paper, in light and dark, for desktop and phone.

  python3 tools/media/diagrams.py

The token numbers are read from the table in docs/capabilities.md, so the picture cannot say something else than the measurement.
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]; OUT = ROOT / 'docs/media'
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"; BLACK = '#111111'
CLAUDE, CODEX, GEMINI = '#F28B66', '#7FD6B2', '#9DB4FF'
THEMES = {'': dict(ink=BLACK, paper='#ffffff', soft='#555555', red='#E5342B', grey='#d4d4d4'), '-dark': dict(ink='#f2f2f2', paper='#0d1117', soft='#a5adb8', red='#ff6b5e', grey='#3d444d')}
C = dict(THEMES[''])


def text(x, y, s, size, color=None, weight=400, anchor='start', tight=0): return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" font-weight="{weight}" fill="{color or C["ink"]}" text-anchor="{anchor}" letter-spacing="{tight}">{s}</text>'
def line(d, color=None, width=6, dash=''): return f'<path d="{d}" fill="none" stroke="{color or C["ink"]}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round"{f" stroke-dasharray={chr(34)}{dash}{chr(34)}" if dash else ""}/>'
def box(x, y, color, name, w=160, h=88, size=27): return f'<rect x="{x - w / 2}" y="{y - h / 2}" width="{w}" height="{h}" rx="8" fill="{color}" stroke="{C["ink"]}" stroke-width="3.5"/>' + text(x, y + size * .34, name, size, BLACK, 750, 'middle')
def note(x, y, w=70, h=54): return f'<g transform="translate({x} {y}) rotate(-5)"><rect x="{-w / 2}" y="{-h / 2}" width="{w}" height="{h}" fill="#FFD43B" stroke="{C["ink"]}" stroke-width="3.5"/>' + ''.join(f'<path d="M{-w / 2 + 12} {-h / 2 + 17 + i * 14}h{w - 24 - i * 14}" stroke="{BLACK}" stroke-width="3.5" stroke-linecap="round"/>' for i in range(2)) + '</g>'


def person(x, y, scale=1, runs=False):
    limbs = 'M0 6 L-28 24 M0 6 L32 -2 M0 44 L-26 74 L-46 66 M0 44 L24 66 L20 96' if runs else 'M0 8 L-22 34 M0 8 L22 34 M0 44 L-16 90 M0 44 L16 90'
    return f'<g transform="translate({x} {y}) scale({scale})" fill="none" stroke="{C["ink"]}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"><circle cy="-32" r="21" fill="{C["paper"]}"/><path d="M0 -11 L0 44 {limbs}"/></g>'


def save(name, w, h, title, body):
    (OUT / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" aria-label="{title}"><title>{title}</title><rect x="2" y="2" width="{w - 4}" height="{h - 4}" fill="{C["paper"]}" stroke="{C["ink"]}" stroke-width="4"/>{body}</svg>')


TANGLE = 'M130 330 C200 210 330 250 300 350 C280 440 160 420 220 330 C290 230 450 240 470 330 C480 400 380 410 340 370 C290 320 370 280 430 340 C500 420 420 520 320 540 C220 556 180 470 250 430 C330 390 420 440 370 500 C320 560 200 540 150 460 C100 390 150 330 230 380'


def before(): return line(TANGLE, C['red'], 5) + box(130, 300, CLAUDE, 'Claude') + box(480, 300, CODEX, 'Codex') + box(310, 560, GEMINI, 'Gemini') + person(305, 408, 1, True)
def after(): return person(700, 400) + text(700, 530, 'you', 27, None, 650, 'middle') + line('M738 404 H792 M968 380 L1010 338 M968 428 L1010 470') + box(884, 404, CLAUDE, 'Claude') + box(1092, 318, CODEX, 'Codex') + box(1092, 490, GEMINI, 'Gemini')


def cover(end):
    name = 'Stop being the messenger. Now: you run back and forth between Claude, Codex and Gemini. With Peerless: you ask Claude, and Claude asks Codex and Gemini.'
    body = text(56, 116, 'Stop being the messenger.', 90, None, 800, tight=-3.5) + text(58, 168, 'Ask one AI. It asks the others and brings you the answer.', 30, C['soft'])
    save(f'cover{end}.svg', 1200, 640, name, body + line('M600 214 V612', width=3, dash='2 12') + before() + after() + text(56, 612, 'Now', 30, C['red'], 750) + text(640, 612, 'With Peerless', 30, None, 750))
    body = text(36, 92, 'Stop being', 72, None, 800, tight=-3.5) + text(36, 168, 'the messenger.', 72, None, 800, tight=-3.5) + text(38, 230, 'Ask one AI. It asks the others', 29, C['soft']) + text(38, 268, 'and brings you the answer.', 29, C['soft'])
    body += text(38, 330, 'Now', 30, C['red'], 750) + f'<g transform="translate(-26 96)">{before()}</g>' + line('M38 744 H522', width=3, dash='2 12') + text(38, 800, 'With Peerless', 30, None, 750) + f'<g transform="translate(-626 516)">{after()}</g>'.replace('translate(-626 516)', 'translate(-578 540) scale(.93)')
    save(f'cover-phone{end}.svg', 560, 1070, name, body)


STEPS = [('You ask', 'in the AI you use'), ('A small note is sent', 'the changed lines, not whole files'), ('Each answers alone', 'so nobody copies'), ('They disagree?', 'each checks the other\'s points'), ('You get one answer', 'and what is still open')]


def picture(i, x, y):
    if i == 0: return person(x - 34, y, .82) + f'<path d="M{x + 2} {y - 52}h64v40h-44l-12 14v-14h-8z" fill="{C["paper"]}" stroke="{C["ink"]}" stroke-width="3.5" stroke-linejoin="round"/>' + text(x + 34, y - 23, '?', 27, None, 800, 'middle')
    if i == 1: return note(x, y + 6, 92, 70)
    if i == 2: return box(x, y - 26, CODEX, 'Codex', 118, 50, 21) + box(x, y + 40, GEMINI, 'Gemini', 118, 50, 21)
    if i == 3: return box(x, y - 26, CODEX, 'Codex', 118, 50, 21) + box(x, y + 40, GEMINI, 'Gemini', 118, 50, 21) + line(f'M{x + 66} {y - 26} q26 32 0 64 m0 0 l3 -13 m-3 13 l13 -5 M{x - 66} {y + 40} q-26 -32 0 -64 m0 0 l-3 13 m3 -13 l-13 5', C['red'], 4)
    return person(x - 34, y, .82) + note(x + 36, y - 2, 70, 54)


def flow(end):
    name = 'What happens when you ask. ' + ' '.join(f'{i + 1}. {a}: {b}.' for i, (a, b) in enumerate(STEPS)).replace('?:', ':'); body = ''
    for i, (a, b) in enumerate(STEPS):
        x = 128 + i * 236; words = b.split(); half = (len(words) + 1) // 2
        body += picture(i, x, 112) + text(x, 240, a, 22, None, 750, 'middle') + text(x, 270, ' '.join(words[:half]), 20, C['soft'], anchor='middle') + text(x, 296, ' '.join(words[half:]), 20, C['soft'], anchor='middle')
        if i < 4: body += line(f'M{x + 100} 112 h32 m0 0 l-10 -9 m10 9 l-10 9', width=4)
    save(f'flow{end}.svg', 1200, 330, name, body); body = ''
    for i, (a, b) in enumerate(STEPS):
        y = 96 + i * 176; body += picture(i, 112, y) + text(224, y + 2, a, 29, None, 750) + text(224, y + 38, b, 21, C['soft'])
        if i < 4: body += line(f'M112 {y + 88} v18 m0 0 l-8 -8 m8 8 l8 -8', width=4)
    save(f'flow-phone{end}.svg', 560, 930, name, body)


def tokens(end):
    rows = [(n, int(a.replace(',', '')), int(b.replace(',', ''))) for n, a, b in re.findall(r'^\| (.+?) \| ([\d,]+) \| ([\d,]+) \|$', (ROOT / 'docs/capabilities.md').read_text(), re.M)]; rows = rows[:3] + rows[-1:]
    name = 'Estimated tokens each AI gets. ' + ' '.join(f'{n}: {a:,} for the whole files, {b:,} with Peerless.' for n, a, b in rows)
    for phone, W, P in (('', 1200, 56), ('-phone', 560, 36)):
        body = text(P, 74, 'Big files: less to read.' if W > 900 else 'Big files: less.', 46, None, 800, tight=-1.5) + text(P, 126, 'Small files: more.', 46, C['red'], 800, tight=-1.5); y = 186; full = W - 2 * P - 110
        for n, a, b in rows:
            body += text(P, y, n[0].upper() + n[1:], 24, None, 650) + text(W - P, y, f'{round(100 - 100 * b / a)}% less' if b < a else 'costs more', 24, None if b < a else C['red'], 750, 'end')
            for k, (v, c) in enumerate(((a, C['grey']), (b, '#FFD43B'))): wide = max(5, full * v / rows[0][1]); body += f'<rect x="{P}" y="{y + 16 + k * 32}" width="{wide:.0f}" height="24" fill="{c}" stroke="{C["ink"]}" stroke-width="2.5"/>' + text(P + wide + 12, y + 35 + k * 32, f'{v:,}', 21, None, 600 if k else 400)
            y += 118
        body += f'<rect x="{P}" y="{y - 16}" width="22" height="22" fill="{C["grey"]}" stroke="{C["ink"]}" stroke-width="2.5"/>' + text(P + 32, y + 2, 'whole files', 21) + f'<rect x="{P + 160}" y="{y - 16}" width="22" height="22" fill="#FFD43B" stroke="{C["ink"]}" stroke-width="2.5"/>' + text(P + 192, y + 2, 'with Peerless', 21) + text(*((W - P, y + 2) if W > 900 else (P, y + 36)), 'Estimated tokens for each AI', 21, C['soft'], anchor='end' if W > 900 else 'start')
        save(f'tokens{phone}{end}.svg', W, y + (32 if W > 900 else 62), name, body)


if __name__ == '__main__':
    for end, colors in THEMES.items(): C.update(colors); cover(end); flow(end); tokens(end)

"""Compare two pictures of the same screen, and tie what was seen to the exact file it was seen in.

Three statements are kept apart: pixels changed, someone suspects a defect, and a rule was checked and broken. A file
name, text read from an image, or one frame of a film never proves more than itself.
"""
import struct, zlib
from pathlib import Path
from . import media_evidence as media
from .evidence import Refused, digest, root_of, scrub
from .journal import Journal


def png(raw, limit=16_000_000):
    """(width, height, RGB bytes) of a normal PNG, without any external program."""
    if raw[:8] != b'\x89PNG\r\n\x1a\n': raise Refused('not a PNG picture')
    at, data, w, h, head = 8, b'', 0, 0, None; palette = b''
    while at + 8 <= len(raw):
        n, kind = struct.unpack('>I4s', raw[at:at + 8]); body = raw[at + 8:at + 8 + n]; at += 12 + n
        if kind == b'IHDR': head = struct.unpack('>IIBBBBB', body); w, h = head[:2]
        elif kind == b'PLTE': palette = body
        elif kind == b'IDAT': data += body
        elif kind == b'IEND': break
    if not head or head[2] != 8 or head[6] or head[3] not in (0, 2, 3, 4, 6) or not 0 < w * h <= limit: raise Refused('this kind of PNG is not supported')
    step = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[head[3]]; size = w * step; d = zlib.decompressobj(); lines = d.decompress(data, (size + 1) * h + 1)
    if len(lines) != (size + 1) * h: raise Refused('damaged picture')
    out = bytearray(); last = bytearray(size)
    for y in range(h):
        f = lines[y * (size + 1)]; row = bytearray(lines[y * (size + 1) + 1:(y + 1) * (size + 1)])
        if f == 1:
            for i in range(step, size): row[i] = (row[i] + row[i - step]) & 255
        elif f == 2: row = bytearray((a + b) & 255 for a, b in zip(row, last))
        elif f == 3:
            for i in range(size): row[i] = (row[i] + ((row[i - step] if i >= step else 0) + last[i]) // 2) & 255
        elif f == 4:
            for i in range(size):
                a = row[i - step] if i >= step else 0; b = last[i]; c = last[i - step] if i >= step else 0; p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c); row[i] = (row[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        elif f: raise Refused('damaged picture')
        last = row
        if head[3] == 2: out += row
        elif head[3] == 6: del (row := bytearray(row))[3::4]; out += row
        elif head[3] == 3: out += b''.join(palette[i * 3:i * 3 + 3] for i in row)
        else: g = row[::step]; out += bytes(x for v in g for x in (v, v, v))
    return w, h, bytes(out)


def picture(root, c, spec):
    """Read one authorized picture or film frame: name.png or clip.mp4#frame=24."""
    from . import live_evidence as live
    name, _, frame = spec.partition('#frame='); suffix = Path(name).suffix.lower()
    if suffix not in media.FORMATS: raise Refused('supported: png, jpg, webp, and film frames like clip.mp4#frame=24')
    with live.Resolver(root, c) as r: raw, _ = r.read(name)
    more = {}; w, h, px = png(raw) if suffix == '.png' else media.decode(raw, suffix, int(frame) if frame else None, more); return dict(spec=spec, sha=digest(raw), width=w, height=h, pixels=px, frame=int(frame) if frame else None, rate=more.get('rate') if frame else None, frames=int(more['frames']) if frame and more.get('frames', '').isdigit() else None)


def incomparable(a, b):
    """Why two pictures cannot be judged against each other, or nothing. A difference in size, film speed or moment would look like a difference in design."""
    if (a['width'], a['height']) != (b['width'], b['height']): return f"{a['width']}×{a['height']} and {b['width']}×{b['height']}. Take both at the same size and scale"
    if (a['frame'] is None) != (b['frame'] is None): return 'a picture and a film frame have no common moment'
    if a['frame'] is not None and a['rate'] != b['rate']: return f"the films run at {a['rate']} and {b['rate']} frames per second, so one number is not one moment"
    if a['frame'] != b['frame']: return f"frame {a['frame']} and frame {b['frame']} are different moments"
    return ''


def differences(a, b, threshold=24, cell=8):
    """Changed cells joined into boxes. Small shifts in shade below the threshold are reported apart."""
    if (a['width'], a['height']) != (b['width'], b['height']): return dict(same_size=False, sizes=[[a['width'], a['height']], [b['width'], b['height']]], regions=[], changed=1.0, shade_only=False)
    w, h = a['width'], a['height']; x, y = a['pixels'], b['pixels']; strong, weak, count = set(), 0, 0
    for r in range(h):
        p, q = x[r * w * 3:(r + 1) * w * 3], y[r * w * 3:(r + 1) * w * 3]
        if p == q: continue
        for col in range(0, w, cell):
            s, t = p[col * 3:(col + cell) * 3], q[col * 3:(col + cell) * 3]
            if s == t: continue
            big = sum(max(abs(s[i + k] - t[i + k]) for k in range(3)) > threshold for i in range(0, len(s) - 2, 3)); count += big
            if big: strong.add((col // cell, r // cell))
            else: weak += 1
    boxes = []
    while strong:
        todo, seen = [strong.pop()], []
        while todo:
            cx, cy = todo.pop(); seen.append((cx, cy))
            for n in [(cx + i, cy + j) for i in (-2, -1, 0, 1, 2) for j in (-2, -1, 0, 1, 2)]:
                if n in strong: strong.remove(n); todo.append(n)
        xs, ys = [s[0] for s in seen], [s[1] for s in seen]; boxes.append(dict(x=min(xs) * cell, y=min(ys) * cell, width=min(w, (max(xs) + 1) * cell) - min(xs) * cell, height=min(h, (max(ys) + 1) * cell) - min(ys) * cell))
    return dict(same_size=True, regions=sorted(boxes, key=lambda b: -b['width'] * b['height'])[:20], changed=round(count / (w * h), 5), shade_only=bool(weak and not count))


def marked(a, regions):
    """The picture with a frame around every changed region, as PNG."""
    w, h = a['width'], a['height']; px = bytearray(a['pixels'])
    for b in regions:
        for t in range(3):
            x0, y0, x1, y1 = max(0, b['x'] - 2 - t), max(0, b['y'] - 2 - t), min(w - 1, b['x'] + b['width'] + 1 + t), min(h - 1, b['y'] + b['height'] + 1 + t)
            for x in range(x0, x1 + 1):
                for y in (y0, y1): px[(y * w + x) * 3:(y * w + x) * 3 + 3] = b'\xd6\x33\x84'
            for y in range(y0, y1 + 1):
                for x in (x0, x1): px[(y * w + x) * 3:(y * w + x) * 3 + 3] = b'\xd6\x33\x84'
    rows = b''.join(b'\0' + bytes(px[r * w * 3:(r + 1) * w * 3]) for r in range(h)); part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)); return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0)) + part(b'IDAT', zlib.compress(rows, 6)) + part(b'IEND', b'')


def compare(store, root, caller, before, after, requirement='', run='', out=''):
    root = root_of(root); c = store.settings(root); a, b = picture(root, c, before), picture(root, c, after); d = differences(a, b); log = Journal(store, root, caller); run = log.current(label=run); written = ''
    if out:
        target = Path(out)
        if target.exists(): raise Refused('the output file already exists')
        target.write_bytes(marked(b, d['regions'])); written = str(target)
    log.append(run, 'message', dict(title='Pictures compared', text=f"{before} and {after}: " + ('different sizes' if not d['same_size'] else 'identical' if not d['changed'] and not d['shade_only'] else 'only shades differ' if d['shade_only'] else f"{len(d['regions'])} regions changed, {d['changed']:.1%} of the pixels"), picture=dict(before=before, before_sha=a['sha'], after=after, after_sha=b['sha'], regions=d['regions']), requirement=requirement, host=False))
    return d | dict(before=dict(spec=before, sha=a['sha'], frame=a['frame']), after=dict(spec=after, sha=b['sha'], frame=b['frame']), says='pixels changed' if d['changed'] else 'only shades differ' if d['shade_only'] else 'no visible change', does_not_say=['that a change is a defect', 'that a rule is broken'] + (['anything about frames that were not looked at'] if a['frame'] is not None or b['frame'] is not None else []), written=written)


def clipped(root, c, spec, box, edge=2):
    """One rule that can be checked from pixels: content inside `box` touches its edge, as a cut-off button does."""
    p = picture(root_of(root), c, spec); x, y, w, h = box
    if x < 0 or y < 0 or w < 8 or h < 8 or x + w > p['width'] or y + h > p['height']: raise Refused('the region is outside the picture')
    at = lambda i, j: p['pixels'][(j * p['width'] + i) * 3:(j * p['width'] + i) * 3 + 3]; sides = dict(left=[at(x + e, j) for e in range(edge) for j in range(y, y + h)], right=[at(x + w - 1 - e, j) for e in range(edge) for j in range(y, y + h)], top=[at(i, y + e) for e in range(edge) for i in range(x, x + w)], bottom=[at(i, y + h - 1 - e) for e in range(edge) for i in range(x, x + w)])
    ring = [q for v in sides.values() for q in v]; back = max(set(ring), key=ring.count); far = lambda q: max(abs(q[k] - back[k]) for k in range(3)) > 60          # the background is what most of the edge shows
    hit = [k for k, v in sides.items() if sum(map(far, v)) >= 2]; return dict(spec=spec, sha=p['sha'], rule='nothing inside the region touches its edge', broken=bool(hit), sides=hit, evidence='verified violation' if hit else 'rule holds in this picture')


def claim(store, root, caller, spec, text, kind='suspected', requirement='', opened=False, run=''):
    """Record what somebody says about a picture, for exactly these bytes."""
    if kind not in ('suspected', 'verified'): raise Refused('a statement is suspected or verified')
    if kind == 'verified' and not opened: raise Refused('only a reviewer that really opened the pixels, or a pixel rule, can verify a picture')
    if scrub(text)[1]: raise Refused('the text looks like it contains private data')
    p = picture(root_of(root), store.settings(root_of(root)), spec); log = Journal(store, root, caller); log.append(log.current(label=run), 'message', dict(title='Verified in the picture' if kind == 'verified' else 'Suspected in the picture', text=text, picture=dict(after=spec, after_sha=p['sha']), requirement=requirement, kind=kind, host=False)); return dict(spec=spec, sha=p['sha'], kind=kind)


def standing(store, root, caller='claude', run=''):
    """Every statement about a picture, and whether the file still is that picture."""
    root = root_of(root); c = store.settings(root); log = Journal(store, root, caller); run = log.current(create=False, label=run); out = []
    for e in log.events(run) if run else []:
        x = e['data'].get('picture') if e['kind'] == 'message' else None
        if not x: continue
        state = 'current'
        for spec, sha in ((x.get('before'), x.get('before_sha')), (x.get('after'), x.get('after_sha'))):
            if not spec: continue
            try: now = picture(root, c, spec)['sha']
            except Refused: state = 'file missing'; break
            if now != sha: state = 'file replaced'; break
        out.append(dict(at=e['at'], statement=e['data'].get('title'), text=e['data'].get('text'), about=x.get('after'), state=state, counts=state == 'current', requirement=e['data'].get('requirement') or None))
    return out


def save_test_picture(path, w, h, paint):
    """Used by the example and the tests: draw a small picture without any image library."""
    px = bytearray(b'\xff' * (w * h * 3))
    for x, y, bw, bh, rgb in paint:
        for j in range(max(0, y), min(h, y + bh)): px[(j * w + max(0, x)) * 3:(j * w + min(w, x + bw)) * 3] = bytes(rgb) * (min(w, x + bw) - max(0, x))
    Path(path).write_bytes(marked(dict(width=w, height=h, pixels=bytes(px)), []))

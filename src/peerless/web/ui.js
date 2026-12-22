// The components of the workspace. They know nothing about where the data comes from: the labelled example and a real
// project use the same ones. Text is always placed as text. Nothing here builds markup from a string.
import ICONS from './icons.js';

const SVG = 'http://www.w3.org/2000/svg';
export const $ = id => document.getElementById(id);
export const h = (t, p, ...k) => ({t, p: p || {}, k: k.flat(Infinity).filter(x => x !== null && x !== undefined && x !== false && x !== '').map(x => typeof x === 'number' ? String(x) : x)});
export const words = x => x === null || x === undefined || x === false ? '' : typeof x === 'object' ? Array.isArray(x) ? x.map(words).join('') : x.t === 'svg' ? '' : x.k.map(words).join('') : String(x);

// --- putting a description on the page, changing only what is different. Focus, drafts and scroll positions stay.
function attribute(e, name, v, old) {
  if (name === 'style') { for (const k of Object.keys(old || {})) if (!v || !(k in v)) e.style.removeProperty(k); for (const [k, x] of Object.entries(v || {})) if (!old || old[k] !== x) e.style.setProperty(k, x); return; }
  if (name === 'value') { if (e.value !== String(v ?? '')) e.value = v ?? ''; if (e.tagName === 'INPUT') e.setAttribute('value', v ?? ''); return; }
  if (name === 'draft') { if (old === undefined || old !== v) e.value = v; return; }          // set by us only when it changed, never over what is being typed
  if (name === 'cls') name = 'class';
  if (typeof v === 'boolean' || v === undefined || v === null) { if (v) e.setAttribute(name, ''); else e.removeAttribute(name); if (name in e && typeof e[name] === 'boolean') e[name] = !!v; return; }
  e.setAttribute(name, v);
}
function create(v, ns) {
  if (typeof v === 'string') return document.createTextNode(v);
  const space = v.t === 'svg' ? SVG : ns, e = space ? document.createElementNS(space, v.t) : document.createElement(v.t);
  for (const [k, x] of Object.entries(v.p)) if (k !== 'key' && k !== 'value') attribute(e, k, x);
  for (const x of v.k) e.append(create(x, space));
  if ('value' in v.p) attribute(e, 'value', v.p.value);
  e._v = v; return e;
}
const same = (e, v) => typeof v === 'string' ? e.nodeType === 3 : e.nodeType === 1 && e._v && e._v.t === v.t && e._v.p.key === v.p.key && e._v.p.id === v.p.id;
function update(e, v) {
  if (typeof v === 'string') { if (e.data !== v) e.data = v; return; }
  const old = e._v; if (old === v) return;
  for (const k of Object.keys(old.p)) if (!(k in v.p) && k !== 'key') k === 'value' ? 0 : attribute(e, k, undefined, old.p[k]);
  for (const [k, x] of Object.entries(v.p)) if (k !== 'key' && (k === 'value' || old.p[k] !== x)) attribute(e, k, x, old.p[k]);
  children(e, v.k, e.namespaceURI === SVG ? SVG : undefined); if ('value' in v.p) attribute(e, 'value', v.p.value); e._v = v;
}
export function children(e, list, ns) {
  const keyed = new Map(); for (const c of e.childNodes) if (c._v && c._v.p.key !== undefined) keyed.set(c._v.p.key, c);
  let at = e.firstChild;
  for (const v of list) {
    const key = typeof v === 'object' ? v.p.key : undefined; let c = key !== undefined ? keyed.get(key) : at;
    if (c && same(c, v)) { if (c !== at) e.insertBefore(c, at); else at = at.nextSibling; update(c, v); }
    else { const n = create(v, ns); e.insertBefore(n, at); if (at && key === undefined && at.nodeType === n.nodeType && !(at._v && at._v.p.key !== undefined)) { const gone = at; at = at.nextSibling; gone.remove(); } }
  }
  while (at) { const next = at.nextSibling; at.remove(); at = next; }
}

// --- small parts
export const I = name => { const parts = ICONS[name]; return parts ? h('svg', {xmlns: SVG, width: '24', height: '24', viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', cls: 'lucide lucide-' + name, 'aria-hidden': 'true'}, parts.map(([t, p]) => h(t, p))) : null; };
export const B = (a, label, icon = '', cls = 'outline', title = '', more = {}) => h('button', {type: 'button', cls, 'data-a': a, 'aria-label': title || words(label).trim() || icon, title: title || words(label).trim() || icon, ...more}, icon && I(icon), label && h('span', {cls: 'txt'}, label));
export const ic = (a, icon, title, cls = '', more) => B(a, '', icon, 'icon ' + cls, title, more);
export const pill = (s, c = '') => h('span', {cls: 'pill ' + c}, s);
export const dot = () => h('i', {cls: 'dot pulse'});
export const space = () => h('div', {cls: 'sp'});
export const card = (...k) => h('div', {cls: 'box'}, k);
export const tile = (a, icon, l, d) => h('button', {type: 'button', cls: 'box tile', 'data-a': a}, I(icon), h('h3', null, l), h('p', null, d));
export const pair = (a, b, more) => h('div', {cls: 'between', ...more}, a, b);
export const rows = list => h('div', {cls: 'stack'}, list.map(([l, r]) => pair(h('span', {cls: 'muted'}, l), h('b', null, r))));
export const sub = (t, d = '') => [h('h2', null, t), d && h('p', {cls: 'description'}, d), space()];
export const p = (...k) => h('p', null, k);
export const note = (...k) => h('p', {cls: 'description'}, k);
export const small = (...k) => h('small', null, k);
export const wrap = (...k) => h('div', {cls: 'wrap'}, k);
export const mono = (...k) => h('code', null, k);
export const label = t => h('label', null, t);
export const input = (id, v, more) => h('input', {cls: 'field wide', id, value: v, ...more});
export const select = (id, options, at = 0, more) => h('select', {id, value: String(at), ...more}, options.map((s, i) => h('option', {value: String(i), selected: i === at}, s)));
export const tabs = (labels, at, pre, name = 'Views') => h('div', {cls: 'tabs', role: 'group', 'aria-label': name}, labels.map((l, i) => B(pre + i, l, '', i === at ? 'active' : '', '', {'aria-pressed': String(i === at)})));
export const out = () => h('div', {id: 'out', role: 'status'});
export const cases = list => rows(list.map(([l, s, c]) => [l, pill(s, c)]));
export const face = seat => h('span', {cls: 'face ' + seat.name}, h('img', {src: seat.mark, alt: ''}));
export const check = (l, r, icon = 'check-circle-2', c = 'good', a = 'tab3') => h('button', {type: 'button', cls: 'check', 'data-a': a}, h('span', {cls: c + ' row'}, I(icon)), l, h('small', {cls: c}, r));
export const cta = c => c && B(c.a, c.label, c.icon, c.cls || 'wide primary', '', c.more);
const brand = () => h('svg', {viewBox: '0 0 32 34', fill: 'none', 'aria-hidden': 'true'}, h('path', {fill: '#b9a1ff', d: 'M2 9 17 1l13 7-15 8-7-4 15-8-6-3L2 9Z'}), h('path', {fill: '#9877ff', d: 'M2 9l6 3v20l-6-4zM10 14l5 3 15-8v7l-15 8-5-3z'}), h('path', {fill: '#cbbaff', d: 'M10 23l5 3 8-4v4l-13 7z'}));

export const ROUTES = [['Live room', 'audio-lines'], ['Reviews', 'scan-line'], ['Builds', 'blocks'], ['Evidence map', 'waypoints'], ['Experiments', 'flask-conical'], ['Activity', 'history'], ['Providers', 'boxes'], ['Settings', 'settings-2']];
export const TOOLS = [['workflow', 'Evidence map', 'Trace a requirement to the exact patch.'], ['git-fork', 'Decision branches', 'Change one assumption and compare outcomes.'], ['test-tubes', 'Dispute lab', 'Test two conflicting predictions.'], ['layers', 'Parallel fixes', 'Integrate two independent patches.'], ['gauge', 'Review planner', 'Estimate coverage and call budget.'], ['scan-eye', 'Visual review', 'Inspect a render against its reference.'], ['brain', 'Learning', 'Replay a reversible local policy.'], ['receipt-text', 'Portable receipts', 'Verify a receipt against a target.'], ['plug', 'Adapter studio', 'Connect a simulated provider.']];
export const HUES = ['#ff9567', '#4fe6ca', '#9b8dff'];

// --- the frame
export const nav = m => h('aside', {'aria-label': 'Workspace'},
  h('div', {cls: 'brand row'}, brand(), 'Peerless', ic('collapse', 'panel-left', 'Toggle sidebar')),
  h('div', {cls: 'sideflow'}, B('new', m.words.newRoom, 'plus', 'wide outline newroom'), space(), h('div', {cls: 'cap'}, 'Workspace'),
    ROUTES.slice(0, 6).map(([l, i], n) => B('p' + n, n === 1 && m.open ? [l + ' ', h('span', {cls: 'pill'}, String(m.open))] : l, i, 'nav ' + (m.page === n ? 'active' : ''), '', m.page === n ? {'aria-current': 'page'} : {})),
    h('div', {cls: 'label between cap'}, (m.words.recent || 'Recent rooms') + ' ', ic('rename', 'pencil', 'Rename current room')),
    m.rooms.map((r, i) => B('room' + i, h('span', {cls: 'row'}, h('i', {cls: 'dot ' + (r.on ? 'good' : '')}), h('span', {cls: 'truncate'}, r.name)), '', 'nav room ' + (r.on ? 'active' : ''), '', {key: r.key}))),
  h('div', {cls: 'lower'}, B('tour', m.words.guide, 'compass', 'nav'), B('p6', 'Providers', 'boxes', 'nav ' + (m.page === 6 ? 'active' : '')), B('p7', 'Settings', 'settings-2', 'nav ' + (m.page === 7 ? 'active' : ''))),
  h('div', {cls: 'user'}, h('span', {cls: 'avatar'}, m.user.initials), h('div', {cls: 'grow'}, h('b', null, m.user.name), h('br'), small(m.user.note)), ic('theme', m.light ? 'moon' : 'sun', 'Change theme')));
export const header = m => h('header', {cls: 'between'},
  h('div', {cls: 'row'}, ic('collapse', 'panel-left', 'Menu', 'mobile'), B('project', [m.project, I('chevron-down')], 'folder-git-2', 'quiet row gap'), h('span', {cls: 'crumb hide760'}, '/'), h('b', {cls: 'hide760'}, ROUTES[m.page][0])),
  h('div', {cls: 'row gap'}, B('about', m.source.label, m.source.icon, 'quiet sim'), ic('terminal', 'square-terminal', 'Terminal view'), B('search', h('kbd', {cls: 'hide760'}, '⌘ K'), 'search', 'quiet', 'Command palette'), ic('focus', m.focused ? 'minimize' : 'maximize', 'Focus mode', 'hide760'), ic('panel', 'panel-right', 'Review details', 'onlysmall')));
export const aurora = m => h('div', {cls: 'aurora', key: 'aurora'}, h('canvas', {id: 'wave', 'aria-hidden': 'true'}), m.seats.map((s, i) => h('button', {type: 'button', 'data-a': 'person' + i, style: {'--h': HUES[i]}, cls: 'seat ' + (s.off ? 'off' : '') + (s.unknown ? ' unknown' : '')}, h('span', {cls: 'orb'}, h('img', {alt: '', src: s.mark})), s.name, h('small', null, s.role))));

// --- the room
export const codebox = d => h('div', {cls: 'codebox'}, pair(h('span', {cls: 'row gap mono'}, I('file-code-2'), d.path), pill(d.tag)), d.lines.map(l => h('div', {cls: 'line' + (l.kind ? ' ' + l.kind : '') + (l.on ? ' on' : ''), ...(l.a ? {'data-a': l.a, tabindex: '0', role: 'button'} : {})}, l.n !== undefined && h('span', null, String(l.n)), l.text)));
const message = (m, e, i) => h('article', {cls: 'msg', key: e.key, id: 'event-' + e.key}, e.seat ? face(e.seat) : h('span', {cls: 'avatar'}, e.icon ? I(e.icon) : m.user.initials),
  h('div', {cls: 'grow'}, pair(h('div', {cls: 'row'}, h('b', null, e.name), e.model && h('span', {cls: 'sub hide760'}, e.model), small(e.time)), e.challenge && !m.replay ? B('challenge' + i, 'Challenge', 'message-circle-question', 'quiet sm') : null), p(e.text), e.diff && codebox(e.diff), e.more));
const player = r => h('div', {cls: 'box between track', key: 'track'}, ic('prev', 'skip-back', 'Previous event'), ic('play', r.playing ? 'pause' : 'play', 'Toggle playback'), ic('next', 'skip-forward', 'Next event'), h('input', {cls: 'grow', type: 'range', 'aria-label': 'Replay position', min: '0', max: String(r.count - 1), value: String(r.at), id: 'seek'}), small(`${r.at + 1}/${r.count}`), r.inspect && B('moment', 'Inspect', 'scan-eye', 'quiet', 'Inspect at this moment'), B('speed', r.speed + '×', '', 'quiet'), B('replay', 'Live', '', 'quiet'));
export const conversation = m => [aurora(m), m.replay && player(m.replay), (m.replay ? m.events.slice(0, m.replay.at + 1) : m.events).map((e, i) => message(m, e, i)), m.busy && h('div', {cls: 'msg accent', key: 'busy', role: 'status'}, m.busy), m.empty && !m.events.length && h('div', {cls: 'msg', key: 'empty'}, h('div', {cls: 'grow'}, m.empty))];
export const changes = m => { const c = m.changes; return [pair(h('h3', null, 'Compare files'), select('scopeSel', c.scopes, c.scope, {'aria-label': 'Which copy'})), c.files.length ? tabs(c.files, c.file, 'file', 'Files') : null, space(),
  c.panes.length > 1 ? h('div', {cls: 'grid sideDiff'}, c.panes.map(x => h('div', null, codebox(x.diff), x.pill && pill(...x.pill)))) : c.panes.map(x => codebox(x.diff)), c.empty && note(c.empty), space(),
  c.test && card(pair(h('b', null, c.test.title), pill(...c.test.pill)), space(), c.test.pending ? p(c.test.pending) : cases(c.test.cases), space(), cta(c.test.cta)), space(), wrap(c.buttons.map(x => B(...x)))]; };
export const evidence = m => [sub('Evidence map', m.evidence.note), h('div', {cls: 'rail'}, m.evidence.nodes.map(n => h('button', {type: 'button', cls: 'node', 'data-a': n.a}, h('span', {cls: 'nodeicon'}, I(n.icon)), h('span', {cls: 'grow'}, n.label), pill(n.value, n.tone)))), space(), wrap(m.evidence.buttons.map(x => B(...x)))];
export const receipt = m => { const r = m.receipt; return [sub('Review receipt', r.note), r.notice && h('p', {cls: 'notice'}, r.notice), card(pair(h('b', null, r.version), pill(...r.pill)), space(), rows(r.rows), space(), cta(r.cta)), space(), wrap(r.buttons.map(x => B(...x)))]; };
export const inspector = m => { const s = m.status; return [
  h('div', {cls: 'block'}, pair(h('h3', null, 'Review status'), ic('tab3', 'receipt-text', 'Open receipt')),
    h('div', {cls: 'verdict'}, h('span', {cls: 'meter ' + s.tone, style: {'--pc': s.percent + '%'}}, I(s.icon)), h('div', null, h('b', {id: 'verdict'}, s.verdict), h('br'), small(s.line))),
    s.checks.map(c => check(c.label, c.value, c.icon, c.tone, c.a)), h('div', {style: {height: '12px'}}), m.page === 0 && (m.tab === 1 || m.tab === 3) ? B('tab0', 'Back to conversation', 'messages-square', 'wide outline') : cta(m.cta)),
  h('div', {cls: 'block'}, pair(h('h3', null, 'Findings'), pill(...m.findings.pill)), m.findings.list.map(f => h('button', {type: 'button', cls: 'finding', 'data-a': f.a}, h('div', {cls: 'row gap ' + f.tone}, I(f.icon), h('b', null, f.title)), h('p', null, f.text), h('span', {cls: 'mono'}, f.where))), m.findings.empty && note(m.findings.empty)),
  h('div', {cls: 'block'}, pair(h('h3', null, 'Review scope'), ic('scope', 'sliders-horizontal', 'Scope and permissions')), h('div', {cls: 'row muted branch'}, I('git-branch'), h('span', {cls: 'mono'}, m.scope.branch)), m.scope.files.map(f => check(f.name, f.delta, 'file-code-2', 'muted', f.a))),
  h('div', {cls: 'block'}, pair(h('h3', null, 'Call budget'), B('tool4', m.budget.used + ' / ' + m.budget.total, '', 'quiet mono')), h('div', {cls: 'progress', style: {margin: '8px 0 12px'}}, Array.from({length: Math.min(40, m.budget.total)}, (_, i) => h('i', {style: i < m.budget.used ? {background: 'var(--lilac)'} : {}}))), small(m.budget.note))]; };
export const composer = m => h('div', {cls: 'composer'}, h('input', {id: 'ask', 'aria-label': 'Message', placeholder: m.composer.hint, draft: m.composer.draft, autocomplete: 'off'}),
  pair(h('div', {cls: 'row gap'}, ic('attach', 'paperclip', m.words.attach), B('mode', m.composer.mode + ' ⌄', m.composer.icon, 'quiet'), h('small', {cls: 'truncate hide760'}, m.composer.attachment)), h('div', {cls: 'row'}, ic('notes', 'notebook-pen', 'Private notes'), B('send', '', 'send', 'primary', 'Preview message'))));
const room = m => h('main', {cls: 'main', key: 'room'}, h('section', {cls: 'center'},
  h('div', {cls: 'heading'}, pair(h('div', {cls: 'row grow'}, h('h1', {cls: 'truncate'}, m.room.name), pill([dot(), m.replay ? 'Replay' : m.room.state], m.replay ? 'accent' : m.room.tone)), h('div', {cls: 'row gap'}, ic('rename', 'ellipsis', 'Room options'), ic('replay', m.replay ? 'radio' : 'history', m.replay ? 'Jump to live' : 'Replay'), B('handoff', 'Handoff', 'repeat-2', 'outline'))),
    tabs(['Conversation', ['Changes ', pill(String(m.changed))], 'Evidence', 'Receipt'], m.tab, 'tab')),
  h('div', {cls: 'scroll thread', id: 'scroll', tabindex: '-1'}, [conversation, changes, evidence, receipt][m.tab](m), space()),
  m.tab === 0 && !m.replay && [m.unseen ? B('latest', m.unseen, 'arrow-down', 'latest') : null, h('div', {cls: 'compactStatus'}, h('div', null, h('b', null, m.status.verdict), h('br'), small(m.compact)), cta(m.cta)), composer(m)]), h('section', {cls: 'inspector' + (m.side ? ' along' : ''), 'aria-label': 'Review details'}, m.side || inspector(m)));
export const frame = m => [nav(m), h('div', {cls: 'frame'}, header(m), m.page ? h('main', {cls: 'main single', key: 'page' + m.page}, h('div', {cls: 'page'}, m.body)) : room(m))];

// --- pages that both sources fill
export const roomList = list => list.map(r => h('button', {type: 'button', cls: 'box between wide', style: {'text-align': 'left'}, 'data-a': r.a}, h('span', {cls: 'row grow'}, I('messages-square'), h('span', {cls: 'truncate'}, r.name)), pill(r.verdict, r.tone)));
export const experiments = (list, after) => [sub('Experiments', 'Explore a decision in this room without editing your project.'), h('div', {cls: 'grid grid3 exps'}, list.map(([i, l, d], n) => tile('tool' + n, i, l, d))), space(), after];

// --- dialog and short messages. The element keeps the focus rules of the browser, and focus returns where it was.
let before = null;
let boxes = 0;          // every dialog is built anew: a disabled button or typed text must not carry over into the next one
export function openBox(title, ...k) {
  const d = $('modal'); if (!d.open) before = document.activeElement;
  children(d, [h('div', {cls: 'dialog', key: 'box' + ++boxes}, pair(h('h2', {id: 'boxtitle', tabindex: '-1'}, title), ic('close', 'x', 'Close')), space(), h('div', {cls: 'stack'}, k))]);
  if (!d.open) d.showModal(); else if (!d.contains(document.activeElement) || document.activeElement === d) $('boxtitle').focus({preventScroll: true}); d.scrollTop = 0;
}
export function closeBox() { const d = $('modal'); if (d.open) d.close(); }
export function focusBack() { if (before && before.isConnected) before.focus({preventScroll: true}); before = null; }
export const fill = (...k) => { if ($('out')) children($('out'), k.flat(Infinity).filter(Boolean)); };
let timer; export function say(t) { const e = $('toast'); e.textContent = t; e.className = 'show'; clearTimeout(timer); timer = setTimeout(() => { e.className = ''; }, 2900); }

// --- the ribbon. Decoration only: it never shows work or certainty. It rests when hidden, reduced or switched off.
let cycle = 0, canvas = null, t = 0;
export function wave(motion) {
  const c = $('wave'); if (!c) { cancelAnimationFrame(cycle); canvas = null; return; }
  const still = !motion || matchMedia('(prefers-reduced-motion: reduce)').matches; if (c === canvas && c._still === still && c._w === c.clientWidth && c._h === c.clientHeight) return;
  cancelAnimationFrame(cycle); if (c !== canvas || still) t = 0; canvas = c; c._still = still; const ctx = c.getContext('2d'); let w, hh, grad, last = 0;
  function draw(ms) {
    if (!c.isConnected) return;
    if (ms - last > 40 || !w) { last = ms;
      if (w !== c.clientWidth || hh !== c.clientHeight) { w = c._w = c.clientWidth; hh = c._h = c.clientHeight; c.width = w * 2; c.height = hh * 2; ctx.scale(2, 2); grad = ctx.createLinearGradient(0, 0, w, 0); ['#fa724a', '#ff986a', '#c087ff', '#49e1c0', '#62c8f8', '#8074ff', '#cf85ff'].forEach((col, i) => grad.addColorStop(i / 6, col)); }
      ctx.clearRect(0, 0, w, hh); ctx.globalCompositeOperation = 'lighter';
      for (let j = 0; j < 3; j++) { const x = w * (.2 + j * .3), y = hh * .36, r = w * .26, g = ctx.createRadialGradient(x, y, 1, x, y, r); g.addColorStop(0, ['#ff70454f', '#13cdb342', '#6e48ff56'][j]); g.addColorStop(1, '#00000000'); ctx.fillStyle = g; ctx.globalAlpha = 1; ctx.fillRect(0, 0, w, hh); }
      for (let j = 0; j < 2; j++) for (let i = 0; i < 42; i++) { const a = i / 41; ctx.beginPath(); for (let x = 0; x <= w + 3; x += 3) { const u = x / w; ctx.lineTo(x, hh * (.362 + .145 * Math.sin(u * 14 + t + j * 2.6 + a * 2) + .075 * Math.cos(u * 24 - t * .74 + 3 * a) + .14 * (a - .5) * Math.sin(u * 27 + 1.5 * t))); } ctx.strokeStyle = grad; ctx.globalAlpha = (.078 + Math.pow(a, 6) * .55) * (j ? .56 : 1); ctx.lineWidth = .62; ctx.stroke(); }
      ctx.fillStyle = '#fff'; for (let i = 0; i < 95; i++) { ctx.globalAlpha = .14 + .24 * Math.abs(Math.sin(i * 9 + t)); ctx.fillRect((Math.sin(i * 123.45) * 8127 + 9000) % w, hh * (.04 + ((i * 37) % 77) / 107) + 4 * Math.sin(t + i), 1.15, 1.15); } t += .013; }
    if (!still && !document.hidden && seen) cycle = requestAnimationFrame(draw);
  }
  eye.disconnect(); seen = true; if (!still) eye.observe(c); draw(1); awake = still ? null : () => { cancelAnimationFrame(cycle); cycle = requestAnimationFrame(draw); };
}
let seen = true; const eye = new IntersectionObserver(([e]) => { const was = seen; seen = e.isIntersecting; if (seen && !was) awake?.(); });          // scrolled out of sight: rest
let awake = null; document.addEventListener('visibilitychange', () => { if (!document.hidden && canvas && awake) awake(); });

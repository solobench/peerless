// Starts the workspace on the labelled example (/example) or on the opened project, and handles what both have in common.
import {$, h, B, children, frame, codebox, openBox, closeBox, focusBack, wave, inspector, ROUTES, TOOLS} from './ui.js';

const ui = {page: 0, tab: 0, scope: 0, file: 0, replay: -1, playing: null, speed: 1, zoom: 1, light: false, contrast: false, motion: true, focused: false};
const example = location.pathname === '/example' || document.documentElement.dataset.source === 'example'; let source, model, asked = null;

const shell = {
  children, codebox, ui,
  render(bottom = false) {
    const s = $('scroll'), top = s ? s.scrollTop : 0, near = s ? s.scrollHeight - s.clientHeight - s.scrollTop < 40 : true;
    model = source.model(); document.body.classList.toggle('light', ui.light); document.body.classList.toggle('contrast', ui.contrast); document.body.classList.toggle('focus', ui.focused);
    document.title = `${model.status.verdict} · ${model.project}`; children($('app'), frame(model)); wave(ui.motion);
    const t = $('scroll'); if (t) t.scrollTop = bottom === true ? 1e6 : bottom === 'follow' && near ? 1e6 : top; return near;
  },
  go(page, tab = 0, bottom = false) { stop(); ui.replay = -1; ui.page = page; ui.tab = tab; ui.file = 0; ui.scope = 0; closeBox(); document.body.classList.remove('menu'); shell.render(bottom); if (!bottom && $('scroll')) $('scroll').scrollTop = 0; const main = document.querySelector('.main.single'); if (main) main.scrollTop = 0; },
  draft(v) { if ($('ask')) $('ask').value = v; },
};
function stop() { clearInterval(ui.playing); ui.playing = null; }
const last = () => source.count() - 1;
function palette() {
  openBox('Command palette', h('input', {cls: 'field', id: 'lookup', placeholder: 'Search actions or experiments…', 'aria-label': 'Search actions', autocomplete: 'off'}), h('div', {id: 'hits', cls: 'stack'}, [...ROUTES.map(([l, i], n) => ['p' + n, l, i]), ...TOOLS.map(([i, l], n) => ['tool' + n, l, i]), ...source.palette].map(([a, l, i]) => B(a, l, i, 'nav')))); $('lookup').focus();
}
export function act(a) {
  if (source.handle(a) !== false) return;
  const m = a.match(/^([a-zA-Z]+)(\d+)$/), n = m ? +m[2] : 0;
  if (m) switch (m[1]) { case 'p': return shell.go(n); case 'tab': return shell.go(0, n); case 'file': shell.go(0, 1); ui.file = n; return shell.render(); }
  switch (a) {
    case 'close': return closeBox();
    case 'receipt': return shell.go(0, 3);
    case 'collapse': if (ui.focused) return act('focus'); document.body.classList.toggle(innerWidth <= 760 ? 'menu' : 'collapsed'); return;
    case 'focus': ui.focused = !ui.focused; return shell.render();
    case 'search': return palette();
    case 'panel': return openBox('Room details', model.side || inspector(model));
    case 'zoom': ui.zoom = ui.zoom === 1 ? 1.1 : ui.zoom === 1.1 ? .9 : 1; document.body.style.zoom = ui.zoom; return shell.render();
    case 'replay': if (ui.replay >= 0) return shell.go(0); shell.go(0); ui.replay = 0; return act('play');
    case 'play': if (ui.playing) stop(); else { if (ui.replay === last()) ui.replay = 0; ui.playing = setInterval(() => { if (ui.replay < last()) ui.replay++; if (ui.replay >= last()) stop(); shell.render(); }, 2300 / ui.speed); } return shell.render();
    case 'speed': ui.speed = ui.speed === 2 ? 1 : 2; if (ui.playing) { act('play'); return act('play'); } return shell.render();
    case 'next': case 'prev': stop(); ui.replay = Math.max(0, Math.min(last(), ui.replay + (a === 'next' ? 1 : -1))); return shell.render();
  }
}

document.addEventListener('click', e => { const b = e.target.closest('[data-a]'); if (b) act(b.dataset.a); else if (e.target === $('modal')) closeBox(); else if (!e.target.closest('aside')) document.body.classList.remove('menu'); });
document.addEventListener('input', e => { const x = e.target; if (x.id === 'lookup') for (const b of $('hits').children) b.hidden = !b.textContent.toLowerCase().includes(x.value.toLowerCase()); source.input?.(x); });
document.addEventListener('change', e => { const x = e.target; if (x.id === 'scopeSel') { ui.scope = +x.value; shell.render(); } if (x.id === 'seek') { stop(); ui.replay = +x.value; shell.render(); } source.change?.(x); });
document.addEventListener('keydown', e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); palette(); }
  else if (e.key === 'Enter' && !e.isComposing && e.target.id === 'ask') act('send');
  else if (e.key === 'Enter' && e.target.id === 'lookup') $('hits').querySelector('button:not([hidden])')?.click();
  else if ((e.key === 'Enter' || e.key === ' ') && e.target.matches?.('.line[data-a]')) { e.preventDefault(); act(e.target.dataset.a); }
  else if (e.key === 'Escape' && !$('modal').open) { document.body.classList.remove('menu'); if (ui.focused) act('focus'); }
  else if (ui.replay >= 0 && !$('modal').open && !/^(INPUT|TEXTAREA|SELECT|BUTTON)$/.test(e.target.tagName)) { if (e.key === ' ') { e.preventDefault(); act('play'); } if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') act(e.key === 'ArrowRight' ? 'next' : 'prev'); }
});
$('modal').addEventListener('close', focusBack); addEventListener('resize', () => { cancelAnimationFrame(asked); asked = requestAnimationFrame(() => wave(ui.motion)); });

const {default: start} = await import(example ? './demo.js' : './live.js'); source = start(ui, shell); ui.tab = Math.max(0, ['', '#changes', '#evidence', '#receipt'].indexOf(location.hash)); shell.render();
if (example) globalThis.peerlessExample = {act, ui, source, render: shell.render, reset(light) { closeBox(); stop(); Object.assign(ui, {page: 0, tab: 0, scope: 0, file: 0, replay: -1, speed: 1, zoom: 1, focused: false}); document.body.classList.remove('focus', 'collapsed', 'menu'); document.body.style.removeProperty('zoom'); source.reset(light); shell.render(); $('toast').className = ''; if ($('scroll')) $('scroll').scrollTop = 0; }};          // lets the design be compared state by state

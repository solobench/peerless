// The clickable chat on the page. Every answer is written here: nothing is sent and no AI is called.
const LINE = 'invites/expiry.py:5';
const ASK = {
  discuss: {label: 'Let them discuss it', you: 'Discuss it.', next: ['fixed', 'read'], count: 'In a real test, a discussion like this used 10,176 tokens of Codex and 29,761 of Gemini.', say: [
    ['Codex', 'Look at the equals sign. At the exact deadline, the link still opens.', LINE],
    ['Gemini', 'I missed that. Codex is right.', '']]},
  fixed: {label: 'I fixed it. Right now?', you: 'I fixed it. Is it right now?', next: ['read'], count: 'Only the conversation and the lines they pointed at were sent again, not the whole file.', say: [
    ['Codex', 'Yes. At the deadline itself, the link is refused now.', LINE]]},
  read: {label: 'Let Codex read a long file', you: 'Let Codex read the handbook. When are guest lists deleted?', next: [], count: 'In a real test, about 19,325 of 19,401 tokens stayed out of Claude. Codex used 17,711 of its own to read the file.', say: [
    ['Codex', '30 days after the event. Only the number of guests is kept.', 'handbook.md:645']]},
};
const START = [['You', 'Ask Codex and Gemini: do old invitation links stop working at the deadline?', ''], ['Codex', 'No. A guest can still get in exactly at the deadline.', LINE], ['Gemini', 'Yes. It compares the time with the deadline.', LINE]];
const el = (tag, name, text) => { const e = document.createElement(tag); if (name) e.className = name; if (text) e.textContent = text; return e; };
const calm = matchMedia('(prefers-reduced-motion: reduce)'), wait = ms => new Promise(done => setTimeout(done, calm.matches ? 0 : ms));

export function chat(root) {
  const log = root.querySelector('.log'), keys = root.querySelector('.keys'), count = root.querySelector('.count'); let run = 0;
  const add = ([who, text, line]) => {
    const row = el('div', 'msg ' + who.toLowerCase()), box = el('div', 'bubble'); row.append(el('b', '', who)); box.append(el('span', '', text)); if (line) box.append(el('code', '', line)); row.append(box); log.append(row); log.scrollTop = log.scrollHeight; return row;
  };
  const offer = names => {
    keys.replaceChildren(...names.map(n => { const b = el('button', '', ASK[n].label); b.type = 'button'; b.addEventListener('click', () => go(n)); return b; }));
    if (names.length < 2) { const b = el('button', 'again', 'Start again'); b.type = 'button'; b.addEventListener('click', () => { start(); keys.querySelector('button').focus(); }); keys.append(b); }
  };
  async function go(name) {
    const mine = ++run, step = ASK[name]; keys.replaceChildren(); count.textContent = ''; add(['You', step.you, '']); log.focus({preventScroll: true});
    for (const m of step.say) { const dots = add([m[0], '…', '']); await wait(900); if (mine !== run) return; dots.remove(); add(m); await wait(500); if (mine !== run) return; }
    count.textContent = step.count; offer(step.next);
  }
  function start() { run++; log.replaceChildren(); START.forEach(add); count.textContent = 'They do not agree. You no longer have to carry messages between them.'; offer(['discuss', 'read']); log.scrollTop = 0; }
  start();
}

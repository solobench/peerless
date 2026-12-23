// One character: "<" on screen, "<=" in Git. frame(root, t) draws the moment t (seconds). The same t always gives the same picture.
export const LENGTH = 13;
const ease = x => x < 0 ? 0 : x > 1 ? 1 : 1 - Math.pow(1 - x, 4), at = (t, from, long = .5) => ease((t - from) / long);
export function build(root, icons = 'example/') {
  const person = (id, name) => `<div class="person" data-p="${id}"><img src="${icons}${id}.svg" alt=""><b>${name}</b><p><span></span><span></span><span></span></p></div>`;
  root.innerHTML = `<div class="in"><p class="where"><span>On your screen</span><span>What Git will commit</span><span>You stage the fix</span></p>
<p class="line">return now &lt;<i class="eq" style="font-style:normal">=</i> expiry</p>
<p class="test"><span class="good">Your test passes</span><span class="bad">The same test fails</span><span class="good">Your test passes</span></p></div>
<div class="people">${person('codex', 'Codex')}${person('gemini', 'Gemini')}</div>
<p class="end"><span>Two other AIs read this version</span><span class="no">Stop. Changes requested.</span><span>The old reviews no longer count</span><span class="yes">Reviewed and checked.</span></p><small>Example with simulated reviewers</small>`;
  const says = {codex: ['Invitations are still accepted exactly at the deadline.', 'Saw the old version', 'Nothing left to object to in this version.'], gemini: ['No problem found in the lines shown.', 'Saw the old version', 'Nothing left to object to in this version.']};
  for (const [id, lines] of Object.entries(says)) root.querySelectorAll(`[data-p="${id}"] span`).forEach((s, i) => { s.textContent = lines[i]; });
}
// each entry: when it comes, when it goes
const show = (el, t, a, b, move = 1.2) => { const i = at(t, a), o = at(t, b, .25); el.style.opacity = i * (1 - o); el.style.transform = `translateY(${(1 - i) * move - o * move * .6}cqw)`; };
export function frame(root, t) {
  const all = s => [...root.querySelectorAll(s)], [w1, w2, w3] = all('.where span'), [p1, p2, p3] = all('.test span'), [e1, e2, e3, e4] = all('.end span'), eq = root.querySelector('.eq');
  show(w1, t, -1, 2.1); show(w2, t, 2.2, 7.9); show(w3, t, 8, 99);
  show(p1, t, .5, 2.1); show(p2, t, 3, 7.9); show(p3, t, 8.7, 99);
  const on = at(t, 2.3, .55) - at(t, 8, .45); eq.style.width = on * .9 + 'ch'; eq.style.opacity = Math.min(1, on * 1.4); eq.style.transform = `translateY(${t < 5 ? (at(t, 2.3, .55) - 1) * .7 : -at(t, 8, .45) * .7}em)`;
  all('.person').forEach((x, i) => { const [a, b, c] = x.querySelectorAll('p span'); show(x, t, 3.8 + i * .25, 99, 2.4); show(a, t, 4.6 + i * .7, 7.9, .6); show(b, t, 8.2, 9.7 + i * .5, .6); show(c, t, 9.95 + i * .5, 99, .6); });
  root.querySelector('.in').style.transform = `translateY(${(1 - at(t, 3.3, .8)) * (root.classList.contains('tall') ? 36 : 13)}cqw)`;          // centred at first, up when the reviewers come
  show(e1, t, 3.8, 5.8); show(e2, t, 6.05, 7.9); show(e3, t, 8.2, 10.6); show(e4, t, 10.9, 99);
}
export function play(root, again) {
  build(root); if (matchMedia('(prefers-reduced-motion: reduce)').matches) { frame(root, 12.5); again.hidden = true; return; }
  let begin = 0, id = 0; const tick = now => { begin = begin || now; const t = (now - begin) / 1000; frame(root, t); if (t < LENGTH) id = requestAnimationFrame(tick); };
  const go = () => { cancelAnimationFrame(id); begin = 0; id = requestAnimationFrame(tick); }; again.addEventListener('click', go); frame(root, 0);
  const seen = new IntersectionObserver(([e]) => { if (e.isIntersecting) { seen.disconnect(); go(); } }, {threshold: .35}); seen.observe(root);          // not before anyone can see it
}

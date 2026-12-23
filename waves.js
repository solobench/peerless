// Three streams of light, one per assistant, crossing behind the page. Still for people who ask for less motion, and paused while out of sight.
const STREAMS = [['255,122,69', 0], ['47,224,176', 2.1], ['127,139,255', 4.2]], LINES = 34;
export function draw(canvas, t) {
  const g = canvas.getContext('2d'), W = canvas.clientWidth, H = canvas.clientHeight, k = Math.min(devicePixelRatio || 1, W < 700 ? 1 : 1.5);
  if (canvas.width !== Math.round(W * k)) { canvas.width = Math.round(W * k); canvas.height = Math.round(H * k); }
  g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H); g.globalCompositeOperation = 'lighter';
  const glow = (x, y, r, c, a) => { const q = g.createRadialGradient(x, y, 0, x, y, r); q.addColorStop(0, `rgba(${c},${a})`); q.addColorStop(1, `rgba(${c},0)`); g.fillStyle = q; g.fillRect(0, 0, W, H); };
  const big = Math.max(W * .38, 260); glow(W * .1, H * .5, big, STREAMS[0][0], .2); glow(W * .9, H * .5, big, STREAMS[2][0], .24); glow(W * .5, H * .7, big, STREAMS[1][0], .14);
  const tall = Math.min(H * .19, 160), mid = H * .57, step = Math.max(6, W / 180);
  for (const [colour, phase] of STREAMS) for (let i = 0; i < LINES; i++) {
    const u = i / (LINES - 1); g.beginPath();
    for (let x = -10; x <= W + step; x += step) { const s = x / W, open = .24 + 1.35 * Math.abs(s - .5), y = mid + Math.sin(s * 5.2 + phase + u * 1.5 + t * .2) * tall * open + Math.sin(s * 11 + phase * 2 - u * 2.2 - t * .31) * tall * .2 * open + (u - .5) * tall * open; x < 0 ? g.moveTo(x, y) : g.lineTo(x, y); }
    g.strokeStyle = `rgba(${colour},${(.46 * (1 - Math.abs(u - .5) * 1.5)).toFixed(3)})`; g.lineWidth = 1.15; g.stroke();
  }
}
export function flow(canvas) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) { draw(canvas, 0); addEventListener('resize', () => draw(canvas, 0)); return; }
  let on = false, last = 0; const tick = now => { if (!on) return; if (now - last > 32) { last = now; draw(canvas, now / 1000); } requestAnimationFrame(tick); };
  new IntersectionObserver(([e]) => { const was = on; on = e.isIntersecting; if (on && !was) requestAnimationFrame(tick); }).observe(canvas); draw(canvas, 0);
}

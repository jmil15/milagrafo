// The demonstration: hold the button and the pill moves; let go and a ready-made sentence appears. No microphone.
{
  const key = document.getElementById('key'), pill = document.getElementById('pill'), said = document.getElementById('said');
  const lines = ['Dinner on Saturday: Eleni brings dessert, we do the rest.', "Hi Sam, thanks for the photos. I'll send mine tonight.",
    'Call the garage before noon and ask about the winter tires.', 'Good idea. Let’s try the shorter version first and see what people say.'];
  const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let state = 'idle', n = 0, frame = 0, timer = 0, since = 0;

  const show = s => {
    state = s;
    since = performance.now();
    cancelAnimationFrame(frame);
    pill.className = s === 'idle' ? '' : s === 'done' ? 'done' : 'on ' + s;
    pill.innerHTML = s === 'done' ? '✓' : '<b></b>'.repeat(s === 'idle' ? 3 : 15);
    if (s === 'listening' || s === 'writing') draw(since);
  };
  const draw = now => {
    const t = (now - since) / 1000;
    [...pill.children].forEach((b, i) => {
      const middle = 1 - Math.abs(i - 7) / 9;
      const k = calm ? middle : state === 'listening' ? middle * (0.45 + 0.55 * Math.abs(Math.sin(t * 7 + Math.abs(i - 7) * 0.9) * Math.sin(t * 2.3 + 1)))
        : Math.max(0, Math.sin(t * 6 - i * 0.55)) ** 2 * 0.45;
      b.style.height = 5 + 27 * k + 'px';
    });
    if (!calm) frame = requestAnimationFrame(draw);
  };
  const start = () => {
    if (state === 'listening' || state === 'writing') return;
    clearTimeout(timer);
    key.classList.add('down');
    key.textContent = 'Listening. Let go to write';
    show('listening');
  };
  const stop = () => {
    if (state !== 'listening') return;
    key.classList.remove('down');
    key.textContent = 'Hold to try it';
    show('writing');
    timer = setTimeout(() => {
      n = (n + 1) % lines.length;
      said.textContent = lines[n];
      show('done');
      timer = setTimeout(() => show('idle'), 900);
    }, 550);
  };
  key.addEventListener('pointerdown', e => { if (e.button === 0) { key.setPointerCapture(e.pointerId); start(); } });
  for (const end of ['pointerup', 'pointercancel', 'lostpointercapture', 'blur']) key.addEventListener(end, stop);
  key.addEventListener('keydown', e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); start(); } });
  key.addEventListener('keyup', e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); stop(); } });
  key.addEventListener('contextmenu', e => e.preventDefault());
  show('idle');
}

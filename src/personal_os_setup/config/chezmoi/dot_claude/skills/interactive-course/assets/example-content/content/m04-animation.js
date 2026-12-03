/* Worked example of SITE.animate (topic: chemistry, collision theory). Shows both modes:
   a canvas particle animation driven by a slider, and an SVG animation. Frames are pure functions of f.t and f.params. */
SITE.add({
  id: 'rates', track: '4 · Animation', title: 'Why heat speeds up a reaction', short: 'Reaction rates', minutes: 6,
  summary: 'Collision theory with a live particle animation: temperature changes how often molecules meet with enough energy.',
  objectives: [
    'Explain why a reaction needs a collision with enough energy, not just any collision.',
    'Predict what raising the temperature does to the number of effective collisions.',
    'Say what a catalyst changes and what it leaves alone.'
  ],
  sections: [
    { id: 'idea', title: 'Collisions that count', html: `
      <p>Particles collide constantly, yet most collisions change nothing. A reaction happens only when two particles meet with at least the <b>activation energy</b> and a workable orientation.</p>
      <div class="callout"><b class="t">Two filters</b>Enough energy <b>and</b> the right orientation. Heat helps the first one only.</div>` },
    { id: 'lab', title: 'Animation: raise the temperature', search: 'particle animation temperature slider effective collisions', html: function (root) {
        root.innerHTML = `<p>Red particles are <b>fast enough to react</b>. Drag the temperature up and watch more of them turn red. Use the timeline to scrub.</p><div class="dyn-anim"></div>
          <div class="callout green"><b class="t">Things to try</b>Set 200 K and note the “fast enough” count; set 600 K and read it again. Pause and scrub back: the frame is identical.</div>`;
        const N = 60, seeds = Array.from({ length: N }, (_, i) => { const r = SITE.rng(i + 1); return { x: r(), y: r(), a: r() * 6.283, s: 0.6 + r() * 0.8, e: r() }; });
        const tri = (v) => { v = ((v % 2) + 2) % 2; return v < 1 ? v : 2 - v; }; // bounce between 0 and 1
        SITE.animate(root.querySelector('.dyn-anim'), {
          label: 'Particles moving faster as temperature rises', height: 300, duration: 12,
          controls: [{ key: 'T', label: 'Temperature', min: 200, max: 800, step: 50, value: 300, unit: 'K' }],
          draw: function (ctx, f) {
            const sp = Math.sqrt(f.params.T / 300) * 0.35, cut = 1 - Math.min(0.9, f.params.T / 900); // energy threshold falls as T rises
            let hot = 0;
            seeds.forEach((s) => {
              const x = tri(s.x + Math.cos(s.a) * s.s * sp * f.t * 0.2) * (f.w - 20) + 10, y = tri(s.y + Math.sin(s.a) * s.s * sp * f.t * 0.2) * (f.h - 20) + 10;
              const fast = s.e * s.s > cut * 0.8; if (fast) hot++;
              ctx.beginPath(); ctx.arc(x, y, 6, 0, 6.283); ctx.fillStyle = fast ? f.c.red : f.c.blue; ctx.globalAlpha = 0.85; ctx.fill();
            });
            ctx.globalAlpha = 1; ctx.fillStyle = f.c.card; ctx.fillRect(6, 6, 210, 24); ctx.fillStyle = f.c.ink; ctx.font = '13px system-ui,sans-serif'; ctx.fillText('fast enough to react: ' + hot + ' / ' + N, 12, 23);
          },
          caption: (f) => 'T = ' + f.params.T + ' K · t = ' + f.t.toFixed(1) + ' s'
        });
      } },
    { id: 'cat', title: 'A catalyst lowers the bar', html: `<div class="cat"></div><p>A catalyst gives the reaction a path with a <b>lower activation energy</b>. The energy of reactants and products, and so the final equilibrium, does not move.</p>` }
  ],
  quiz: [
    { q: 'Why do most collisions between particles produce no reaction?', options: ['Particles never touch', 'They lack the activation energy or the right orientation', 'Collisions destroy the particles', 'Only catalysts cause reactions'], answer: [1], why: 'A collision must carry at least the activation energy and be oriented so bonds can break and form.', ref: 'Module: collisions that count' },
    { q: 'Select ALL that raising the temperature does.', options: ['Particles move faster on average', 'A larger share of collisions reaches the activation energy', 'The activation energy itself disappears', 'The reaction rate usually increases'], answer: [0, 1, 3], why: 'Heat raises speed and the fraction of energetic collisions, so the rate rises. The activation energy of the path is unchanged.', ref: 'Animation: raise the temperature' },
    { q: 'What does a catalyst change?', options: ['The energy of the products', 'The equilibrium position', 'The activation energy of the path taken', 'The total amount of product possible'], answer: [2], why: 'It offers an alternative path with a lower barrier; thermodynamics of reactants and products stays the same.', ref: 'Module: a catalyst lowers the bar' },
    { q: 'At 200 K you see almost no red particles. At 600 K many are red. What is the right reading?', options: ['The particles changed species', 'More particles now exceed the energy needed to react', 'The container shrank', 'A catalyst was added'], answer: [1], why: 'Red marks particles with enough energy; the share grows with temperature.', ref: 'Animation: raise the temperature' },
    { q: 'A reaction is too slow and heating is not allowed. Which change can still speed it up?', options: ['Add a suitable catalyst', 'Remove all particles', 'Lower the temperature further', 'Nothing can'], answer: [0], why: 'A catalyst lowers the activation energy without extra heat.', ref: 'Module: a catalyst lowers the bar' },
    { q: 'Select ALL that are needed for an effective collision.', options: ['Enough energy', 'A suitable orientation', 'A change of colour', 'Particles that meet'], answer: [0, 1, 3], why: 'Particles must meet, with enough energy and a workable orientation. Colour is just a display choice here.', ref: 'Module: collisions that count' }
  ],
  flash: [
    ['Activation energy', 'The minimum energy a collision needs for the reaction to occur.'],
    ['Effective collision', 'A collision with enough energy and a suitable orientation.'],
    ['Catalyst', 'Speeds a reaction by lowering the activation energy; not consumed, equilibrium unchanged.']
  ],
  after: function (root) {
    const h = root.querySelector('.cat');
    if (h) SITE.animate(h, {
      label: 'Energy profile with and without a catalyst', width: 640, height: 220, duration: 6, loop: true,
      svg: function (f) {
        const curve = (peak) => `M40 170 C160 170 200 ${peak} 320 ${peak} S480 110 600 110`;
        const draw = Math.min(1, f.p * 1.25); // both profiles are drawn left to right, then hold
        return `<path d="${curve(40)}" pathLength="1" fill="none" stroke="${f.c.red}" stroke-width="3" stroke-dasharray="${draw} 1"/>
          <path d="${curve(95)}" pathLength="1" fill="none" stroke="${f.c.green}" stroke-width="3" stroke-dasharray="${draw} 1"/>
          <text x="330" y="30" fill="${f.c.red}" font-size="13" text-anchor="middle">without catalyst</text><text x="330" y="88" fill="${f.c.green}" font-size="13" text-anchor="middle">with catalyst (lower barrier)</text>
          <text x="40" y="195" fill="${f.c.muted}" font-size="12">reactants</text><text x="560" y="195" fill="${f.c.muted}" font-size="12">products</text>`;
      }
    });
  }
});
SITE.term('Activation energy', 'The minimum energy a collision needs for a reaction to occur.', 'rates');
SITE.term('Catalyst', 'A substance that lowers the activation energy without being consumed.', 'rates');

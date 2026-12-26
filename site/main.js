// Marketing OS landing page. No libraries, no tracking, no network calls. One animation loop, and the kill switch stops it.
(() => {
  'use strict';
  const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
  const root = document.documentElement, calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), mix = (a, b, k) => a + (b - a) * k;
  const NS = 'http://www.w3.org/2000/svg';
  let killed = false;
  const seen = new WeakMap(), eye = new IntersectionObserver(es => es.forEach(e => seen.set(e.target, e.isIntersecting)), { rootMargin: '10%' });
  const jobs = [];  // [element, fn(time, dt)]: runs only while its element is near the screen
  const each = (el, fn) => { eye.observe(el); jobs.push([el, fn]) };

  // ---------- stamps ----------
  document.body.insertAdjacentHTML('beforeend', '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="rough" x="-5%" y="-10%" width="110%" height="120%"><feTurbulence type="fractalNoise" baseFrequency=".045 .06" numOctaves="3" seed="4" result="n"/><feDisplacementMap in="SourceGraphic" in2="n" scale="4" result="d"/><feTurbulence type="fractalNoise" baseFrequency=".7" numOctaves="2" seed="9"/><feColorMatrix values="0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 -7 4.6"/><feComposite in="d" operator="in"/></filter></svg>');
  const stamp = (host, x, y, r = Math.random() * 26 - 13) => {
    const d = document.createElement('div');
    d.className = 'stamp'; d.style.cssText = `left:${x}px;top:${y}px;--r:${r}deg`;
    d.innerHTML = '<svg viewBox="0 0 260 110"><g fill="none" stroke="currentColor"><rect x="6" y="6" width="248" height="98" stroke-width="7"/><rect x="16" y="16" width="228" height="78" stroke-width="2.500"/></g><text x="130" y="67" text-anchor="middle" textLength="206" lengthAdjust="spacingAndGlyphs" style="font:900 46px Anybody,\'Arial Black\'">APPROVED</text><text x="130" y="86" text-anchor="middle" style="font:700 13px \'Familjen Grotesk\',sans-serif">signed by the owner</text></svg>';
    host.append(d);
    return d;
  };

  // ---------- type that fills its line ----------
  // The display face has a width axis, so each line is stretched to its measure rather than scaled.
  const widest = (el, target, lo = 50, hi = 150) => {
    for (let i = 0; i < 9; i++) { const m = (lo + hi) / 2; el.style.setProperty('--w', m); el.offsetWidth > target ? hi = m : lo = m }
    el.style.setProperty('--w', lo);
    return lo;
  };
  const h1 = $('#headline'), hero = $('.hero');
  let letters = [], lines = [];
  const letter = c => { const s = document.createElement('span'); s.className = 'ch'; s.dataset.c = s.textContent = c === ' ' ? '\u00a0' : c; return s };
  for (const line of $$('.line', h1)) {
    const own = [], put = (node, host) => { const t = node.textContent; node.remove(); for (const c of t) { const s = letter(c); host.append(s); own.push(s) } };
    for (const n of [...line.childNodes]) {
      if (n.nodeType === 3) { const t = n.textContent; n.remove(); for (const c of t) { const s = letter(c); line.insertBefore(s, $('button', line)); own.push(s) } } else put(n.firstChild, n);
    }
    lines.push({ el: line, own, base: 100 });
  }
  const yes = $('.yes');
  yes.insertAdjacentHTML('beforeend', '<svg viewBox="0 0 100 60" preserveAspectRatio="none"><path pathLength="1" vector-effect="non-scaling-stroke" d="M22 7C60 -3 98 8 97 30C96 56 40 60 14 50C-6 41 -1 14 34 6C52 2 70 3 82 9"/></svg>');
  const stretch = $$('.big span, .last span').map(el => ({ el, max: 120 }));
  const fit = () => {
    const w = h1.parentElement.clientWidth - 2 * parseFloat(getComputedStyle(hero).paddingLeft), narrow = innerWidth < 620;
    size = Math.min(w * (narrow ? .19 : .152), innerHeight * (narrow ? .15 : .205));
    h1.style.setProperty('--fs', size + 'px');
    for (const l of lines) { l.own.forEach(s => s.style.removeProperty('--w')); l.base = widest(l.el, w); l.own.forEach(s => { s._w = l.base; s._set = 0 }) }
    for (const s of stretch) s.max = widest(s.el, s.el.closest('.copy')?.clientWidth && innerWidth > 900 ? s.el.closest('.copy').clientWidth : document.body.clientWidth - 2 * parseFloat(getComputedStyle(hero).paddingLeft), 50, 128);
  };

  // ---------- pointer ----------
  const ptr = { x: innerWidth * .72, y: innerHeight * .4, hx: 0, hy: 0, live: false };
  addEventListener('pointermove', e => { ptr.x = e.clientX; ptr.y = e.clientY; ptr.live = true }, { passive: true });

  let mx = 6, my = 4, lock = 0, odd = false, size = 100;
  each(h1, (t, dt) => {
    lock = Math.max(0, lock - dt);
    // Plates slip further apart the further the pointer is from YES. Reach it and they register.
    const y = yes.getBoundingClientRect(), dx = ptr.x - (y.left + y.width / 2), dy = ptr.y - (y.top + y.height / 2), far = clamp(Math.hypot(dx, dy) / innerWidth * 1.7), slip = lock ? 0 : size * .008 + far * size * .04;
    const a = Math.atan2(dy, dx) + (ptr.live || calm ? 0 : t * .5), k = 1 - Math.exp(-dt * 9);
    mx = mix(mx, Math.cos(a) * slip + (lock ? 0 : size * .006), k); my = mix(my, Math.sin(a) * slip * .7, k);
    h1.style.setProperty('--mx', mx.toFixed(2)); h1.style.setProperty('--my', my.toFixed(2));
    if (!ptr.live && !calm) { ptr.x = innerWidth * (.5 + .42 * Math.sin(t * .55)); ptr.y = innerHeight * (.38 + .2 * Math.sin(t * .83)) }
    // Letters near the pointer swell and the rest give up width, so the line keeps its measure.
    // Widths move in whole steps on every other frame: each new width is a new font instance for the browser to build.
    if (odd = !odd) return;
    // Every read happens before the first write, so the browser lays the headline out once a frame.
    const reach = innerWidth * .13, pulls = lines.map(l => {
      const r = l.el.getBoundingClientRect(), v = clamp(1 - Math.abs(ptr.y - (r.top + r.height / 2)) / (r.height * 1.5));
      return l.own.map(s => { if (!v) return 0; const b = s.getBoundingClientRect(); return Math.exp(-(((ptr.x - b.left - b.width / 2) / reach) ** 2)) * v });
    });
    lines.forEach((l, j) => {
      const c = pulls[j], mean = c.reduce((p, q) => p + q, 0) / c.length, s2 = 1 - Math.exp(-dt * 22);
      l.own.forEach((s, i) => {
        s._w = mix(s._w, clamp(l.base * (1 + (c[i] - mean) * .85), 50, 150), s2);
        const w = Math.round(s._w); if (w !== s._set) s.style.setProperty('--w', s._set = w);
      });
    });
  });

  // ---------- halftone field ----------
  const cv = $('#dots'), gl = cv.getContext('webgl', { antialias: false, alpha: false }), taps = [];
  if (gl) {
    const vs = 'attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}';
    const fs = `precision highp float;uniform vec2 R;uniform float T,S;uniform vec2 M;uniform vec3 K[6];
      float blob(vec2 p,vec2 c,float r){return smoothstep(r,r*.1,length(p-c));}
      float ripple(vec2 p){float v=0.;for(int i=0;i<6;i++){float a=K[i].z;if(a<2.4){float d=length(p-K[i].xy);v+=smoothstep(.09,0.,abs(d-a*.75))*(1.-a/2.4);}}return v;}
      vec3 field(vec2 p){float asp=R.x/R.y,tall=step(asp,.8),z=1.-tall*.42;vec2 s=mix(vec2(asp*.77,.56),vec2(asp*.86,.76),tall)+.03*vec2(sin(T*.4),cos(T*.31));s+=(M-s)*.05;
        float sun=smoothstep(.47*z,.42*z,length(p-s));
        float haze=blob(p,s+vec2(.02,-.05*z),1.05*z*z)*.34;
        float y=max(sun*.97,haze);
        float pk=blob(p,s+vec2(.2*cos(T*.5),.2*sin(T*.37)),.5*z)*.42*sun+blob(p,vec2(asp*1.02,1.02)+.06*vec2(sin(T*.6),cos(T*.5)),.62*z)*.55+blob(p,vec2(-.05,-.04)+.05*vec2(cos(T*.5),sin(T*.7)),.42*z)*.32;
        float w=ripple(p);
        float bl=blob(p,M,.2)*.2+w*.42;
        return vec3(clamp(y+w*.4,0.,1.),clamp(pk+blob(p,M,.36*z)*.24,0.,1.),clamp(bl,0.,1.));}
      float dots(vec2 px,float a,float c,int ch){mat2 m=mat2(cos(a),-sin(a),sin(a),cos(a));vec2 q=m*px/c;vec2 id=floor(q)+.5;vec2 at=(id*c)*m;vec3 f=field(vec2(at.x,at.y)/R.y);
        float v=ch==0?f.x:ch==1?f.y:f.z;float r=sqrt(v)*.74;return smoothstep(r+1.1/c,r-1.1/c,length(q-id))*step(.012,v);}
      void main(){vec2 px=gl_FragCoord.xy;float c=S;vec3 o=vec3(.933,.953,.980);
        o*=mix(vec3(1.),vec3(1.,.824,.122),dots(px,.12,c,0));o*=mix(vec3(1.),vec3(1.,.31,.604),dots(px,.9,c,1));o*=mix(vec3(1.),vec3(.141,.314,.941),dots(px,.45,c,2));gl_FragColor=vec4(o,1.);}`;
    const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(s)); return s };
    const pr = gl.createProgram(); gl.attachShader(pr, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(pr); gl.useProgram(pr);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); gl.enableVertexAttribArray(0); gl.bindAttribLocation(pr, 0, 'p'); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    const U = n => gl.getUniformLocation(pr, n), uR = U('R'), uT = U('T'), uS = U('S'), uM = U('M'), uK = U('K');
    let px = .9, py = .6, ratio = 1, slow = 0;
    each(cv, (t, dt) => {
      // A slow graphics chip gets a coarser picture instead of a stutter.
      slow = mix(slow, dt, .05); if (t > 3 && slow > .03 && ratio > .55) { ratio -= .15; slow = .016 }
      const r = cv.getBoundingClientRect(), dpr = Math.min(devicePixelRatio || 1, 1.5) * ratio, w = Math.round(r.width * dpr), h = Math.round(r.height * dpr);
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; gl.viewport(0, 0, w, h) }
      const k = 1 - Math.exp(-dt * 6); px = mix(px, (ptr.x - r.left) / r.height, k); py = mix(py, 1 - (ptr.y - r.top) / r.height, k);
      gl.uniform2f(uR, w, h); gl.uniform1f(uT, calm ? 4 : t); gl.uniform1f(uS, clamp(r.width / 105, 8, 15) * dpr); gl.uniform2f(uM, px, py);
      const K = new Float32Array(18).fill(9); taps.slice(-6).forEach((p, i) => { K[i * 3] = (p.x - r.left) / r.height; K[i * 3 + 1] = 1 - (p.y - r.top) / r.height; K[i * 3 + 2] = t - p.t }); gl.uniform3fv(uK, K);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    });
  } else cv.style.background = 'radial-gradient(circle, #ffd21f 32%, transparent 34%) 0 0/16px 16px';
  let clock = 0;
  hero.addEventListener('pointerdown', e => { if (!e.target.closest('a')) taps.push({ x: e.clientX, y: e.clientY, t: clock }) });

  const approve = (x, y) => {
    const r = hero.getBoundingClientRect(), old = $$(':scope > .stamp', hero);
    if (old.length > 9) old[0].remove();
    stamp(hero, x - r.left, y - r.top); taps.push({ x, y, t: clock }); lock = 1.6;
    h1.classList.remove('bump'); void h1.offsetWidth; h1.classList.add('bump');
  };
  yes.addEventListener('click', e => { const r = yes.getBoundingClientRect(); approve(e.clientX || r.left + r.width / 2, (e.clientY || r.top + r.height / 2) + 10) });

  // ---------- the slip ----------
  const ideas = ['make a launch video for my bakery', 'write a week of posts for my app', 'audit my website and tell me what to fix', 'plan a fair test for my pricing page', 'what should I market this week?'];
  const typed = $('#typed'); let idea = 0, pos = ideas[0].length, dir = 0, wait = 2.2;
  each($('.slip'), (t, dt) => {
    if (calm || (wait -= dt) > 0) return;
    if (!dir) dir = -1;
    pos += dir;
    if (pos < 0) { idea = (idea + 1) % ideas.length; dir = 1; pos = 0; wait = .25; return }
    typed.textContent = ideas[idea].slice(0, pos); wait = dir > 0 ? .035 + Math.random() * .04 : .014;
    if (dir > 0 && pos >= ideas[idea].length) { dir = 0; wait = 2.4 }
  });
  $('#press').addEventListener('click', e => { const s = $('.slip').getBoundingClientRect(); approve(s.left + s.width * (.4 + Math.random() * .3), s.top + 34 + Math.random() * 20) });

  // ---------- desks: the product's own routing rule ----------
  const { desks, routes, rules } = window.MOS, q = $('#q'), tiles = $('#tiles'), answer = $('#answer');
  tiles.innerHTML = desks.map(() => '<li><i></i><span></span></li>').join('');
  $$('li', tiles).forEach((li, i) => { li.lastChild.textContent = desks[i]; li.classList.toggle('off', routes.some(r => r.desk === i && r.off)) });
  const fold = s => ' ' + s.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim().split(' ').map(w => w.length > 3 && /[^s]s$/.test(w) ? w.slice(0, -1) : w).join(' ') + ' ';
  let aim = -1; const wire = $('#wire'), tip = { x: 60, y: 0, live: 0 };
  const route = () => {
    const words = fold(q.value);
    const s = routes.map(r => r.keywords.reduce((n, k) => n + (words.includes(fold(k)) ? k.length : 0), 0)), top = Math.max(...s), r = top ? routes[s.indexOf(top)] : null;
    aim = r ? r.desk : -1;
    $$('li', tiles).forEach((li, i) => { li.classList.toggle('on', i === aim); $('i', li).style.setProperty('--s', top ? Math.max(...s.filter((_, n) => routes[n].desk === i)) / top : 0) });
    answer.replaceChildren();
    const add = (tag, text) => { const e = tag ? document.createElement(tag) : document.createTextNode(text); if (tag) e.textContent = text; answer.append(e) };
    if (aim < 0) { add('', q.value.trim() ? 'No specialist fits that one, so it works it out from the general playbook.' : 'Type something and watch where it goes.'); return }
    if (r.off) { add('b', desks[aim]); add('', ' is switched off. Ads spend money, so nothing happens there without you.'); return }
    add('', 'Goes to '); add('b', desks[aim]); add('', '. It opens the '); add('code', r.skill); add('', ' playbook and leaves its work in '); add('code', r.output); add('', '.');
  };
  q.addEventListener('input', route); route();
  $('#chips').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { q.value = b.textContent; route() } });
  each(tiles.parentElement, (t, dt) => {
    const f = wire.getBoundingClientRect(), li = tiles.children[aim], on = li ? 1 : 0;
    let gx = tip.x, gy = tip.y;
    if (li) { const b = li.getBoundingClientRect(); gx = b.left + b.width / 2 - f.left; gy = b.top - f.top + 18 }
    const k = 1 - Math.exp(-dt * 7); tip.x = mix(tip.x, gx, k); tip.y = mix(tip.y, gy, k); tip.live = mix(tip.live, on, k);
    const sx = Math.min(110, f.width * .2), sag = Math.sin(t * 2.2) * 8;
    wire.firstChild.setAttribute('d', `M${sx} 14C${sx} ${tip.y * .7 + sag} ${tip.x} ${Math.min(0, tip.y - 90) - sag} ${tip.x} ${tip.y}`);
    wire.lastChild.setAttribute('cx', tip.x); wire.lastChild.setAttribute('cy', tip.y); wire.style.opacity = tip.live;
  });

  // ---------- four passes ----------
  const press = $('.pressroom'), rects = [0, 1, 2].map(i => $(`#c${i} rect`)), plates = $$('.plate'), steps = $$('#steps li'), roller = $('.roller'), easel = $('.easel'), seal = $('.seal');
  for (let i = 0; i < 18; i++) $('#rays').insertAdjacentHTML('beforeend', `<rect x="293" y="48" width="14" height="34" rx="7" transform="rotate(${i * 20} 300 300)"/>`);
  let at = 0;
  const passes = (t, dt) => {
    const r = press.getBoundingClientRect(), p = clamp(-r.top / (r.height - innerHeight));
    at = calm ? p : mix(at, p, 1 - Math.exp(-dt * 9));
    const k = at * 4.35, H = easel.clientHeight; let run = -1;
    rects.forEach((c, i) => {
      const v = clamp((k - i - .12) / .72); c.setAttribute('height', 780 * v); if (v > 0 && v < 1) run = i;
      const off = (1 - clamp((k - i - .7) / .5)) * 13 * (i % 2 ? -1 : 1); plates[i].setAttribute('transform', `translate(${(off + (i - 1) * 2.5).toFixed(1)} ${(off * .5).toFixed(1)})`);
      if (run === i) { roller.style.transform = `translateY(${H * v}px)`; roller.style.setProperty('--c', ['var(--sun)', 'var(--pink)', 'var(--blue)'][i]) }
    });
    roller.style.opacity = run < 0 ? 0 : 1;
    const step = clamp(Math.floor(k), 0, 3); steps.forEach((s, i) => { s.classList.toggle('on', i === step); s.classList.toggle('gone', i < step) });
    if (k > 3.35 && !seal.firstChild) stamp(seal, 0, 0, -13); else if (k < 3.2 && seal.firstChild) seal.replaceChildren();
  };
  each(press, passes);

  // ---------- headings stretch as they arrive ----------
  const stretchAll = () => { for (const s of stretch) { const r = s.el.getBoundingClientRect(); if (r.bottom < -80 || r.top > innerHeight + 80) continue; const k = calm ? 1 : clamp((innerHeight - r.top) / (innerHeight * .62)); s.el.style.setProperty('--w', mix(50, s.max, 1 - (1 - k) ** 3).toFixed(1)) } };

  // ---------- claims: the product's own patterns ----------
  const claim = $('#claim'), mirror = $('#mirror'), verdict = $('#verdict'), notes = $('#notes'), tests = rules.map(r => ({ ...r, rx: new RegExp(r.rx, r.i ? 'gi' : 'g') })), label = new RegExp(window.MOS.label, 'i');
  const say = { number: ' is a number with no evidence behind it.', crowd: ' says how many people, with nothing to show it.', speed: ' is a result nobody measured.', health: ' is a health claim with no source.', scarcity: ' is pressure. Is it true?', endorsement: ' speaks for someone else. Where did they say it?' };
  let last = '';
  const check = () => {
    const text = claim.value, hits = []; let base = 0;
    for (const line of text.split('\n')) {
      for (const r of tests) if (!label.test(line) || r.kind === 'boast' || r.kind === 'promise') for (const m of line.matchAll(r.rx)) hits.push([base + m.index, m[0], r.kind]);
      base += line.length + 1;
    }
    hits.sort((a, b) => a[0] - b[0]); mirror.replaceChildren(); let i = 0;
    for (const [s, w, k] of hits) { if (s < i) continue; mirror.append(text.slice(i, s)); const m = document.createElement('mark'); m.className = k in say ? 'num' : 'over'; m.textContent = w; mirror.append(m); i = s + w.length }
    mirror.append(text.slice(i) + '\u200b'); notes.replaceChildren();
    for (const [s, w, k] of hits.filter((h, n) => !hits.slice(0, n).some(g => h[0] < g[0] + g[1].length))) { const li = document.createElement('li'), qu = document.createElement('q'); qu.textContent = w; li.append(qu, say[k] || ' is a boast or a promise nobody has proved.'); notes.append(li) }
    const state = !text.trim() ? '' : hits.length ? 'REFUSED' : 'NO FLAGS';
    if (state === 'NO FLAGS') { const li = document.createElement('li'); li.textContent = 'Nothing here trips the patterns. Next, the reviewer reads it, and then you do.'; notes.append(li) }
    if (state !== last) { verdict.textContent = state; verdict.className = 'mark2' + (hits.length ? '' : ' ok'); void verdict.offsetWidth; verdict.classList.add('pop'); last = state }
    claim.style.height = 'auto'; claim.style.height = claim.scrollHeight + 'px';
  };
  claim.addEventListener('input', check); $('#claims').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { claim.value = b.textContent; check() } });

  // ---------- the pile ----------
  const table = $('#table'), video = $('video', table); let z = 1;
  const cards = $$('.card', table).map((el, i) => ({ el, i, x: 0, y: 0, vx: 0, vy: 0, r: 0, vr: 0, held: false }));
  const homes = [[.5, .06, -3], [.27, .16, 5], [.74, .1, 4], [.08, .08, -7], [.63, .52, -6], [.3, .56, 7], [.86, .46, 9]], small = [[.5, .02, -3], [.0, .1, -6], [1, .3, 5], [.02, .52, 4], [.9, .62, -5], [.3, .7, 6], [.66, .8, -8]];
  const deal = now => cards.forEach((c, i) => {
    const W = table.clientWidth - c.el.offsetWidth, H = table.clientHeight - c.el.offsetHeight, h = (innerWidth < 700 ? small : homes)[i];
    c.tx = clamp(h[0] * W, 8, W - 8); c.ty = clamp(h[1] * table.clientHeight, 0, H); c.tr = h[2] + Math.random() * 4 - 2; c.vx = c.vy = c.vr = 0; c.home = true; c.delay = i * .07;
    if (now) { c.x = c.tx; c.y = c.ty; c.r = c.tr } else { c.x = W / 2; c.y = -c.el.offsetHeight - 200; c.r = Math.random() * 60 - 30 }
  });
  const draw = c => { c.el.style.transform = `translate(${c.x.toFixed(1)}px,${c.y.toFixed(1)}px) rotate(${c.r.toFixed(2)}deg) scale(${c.held ? 1.05 : 1})` };
  const lift = c => { c.el.style.zIndex = ++z };
  for (const c of cards) {
    let ox, oy, lx, ly, lt;
    c.el.addEventListener('pointerdown', e => { if (killed) return; c.held = true; c.home = false; ox = e.clientX - c.x; oy = e.clientY - c.y; lx = e.clientX; ly = e.clientY; lt = e.timeStamp; c.vx = c.vy = 0; lift(c); c.el.classList.add('up'); c.el.setPointerCapture(e.pointerId); if (e.pointerType === 'mouse') e.preventDefault(); c.el.focus({ preventScroll: true }) });
    c.el.addEventListener('pointermove', e => { if (!c.held) return; const d = Math.max(8, e.timeStamp - lt) / 1000; c.vx = mix(c.vx, (e.clientX - lx) / d, .4); c.vy = mix(c.vy, (e.clientY - ly) / d, .4); lx = e.clientX; ly = e.clientY; lt = e.timeStamp; c.x = e.clientX - ox; c.y = e.clientY - oy });
    const drop = e => { if (!c.held) return; c.held = false; c.el.classList.remove('up'); if (e.timeStamp - lt > 90) c.vx = c.vy = 0; c.vr = clamp(c.vx * .12, -260, 260) };
    c.el.addEventListener('pointerup', drop); c.el.addEventListener('pointercancel', drop);
    c.el.addEventListener('keydown', e => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!d || killed) return; e.preventDefault(); c.home = false; lift(c); c.vx += d[0] * 420; c.vy += d[1] * 420 });
    c.el.addEventListener('focus', () => lift(c));
  }
  let dealt = false;
  each(table, (t, dt) => {
    if (!dealt) { const r = table.getBoundingClientRect(); if (r.top < innerHeight * .7) { dealt = true; deal(calm); if (!calm) video.play().catch(() => {}) } }
    const TW = table.clientWidth, TH = table.clientHeight, f = Math.exp(-dt * 3.2);
    for (const c of cards) {
      if (c.held) { c.r = mix(c.r, clamp(c.vx * .012, -18, 18), 1 - Math.exp(-dt * 10)); c.vx *= f }
      else if (c.home) { if ((c.delay -= dt) > 0) { draw(c); continue } const s = 1 - Math.exp(-dt * 7); c.x = mix(c.x, c.tx, s); c.y = mix(c.y, c.ty, s); c.r = mix(c.r, c.tr, s) }
      else {
        c.x += c.vx * dt; c.y += c.vy * dt; c.r += c.vr * dt; c.vx *= f; c.vy *= f; c.vr *= f;
        const w = c.el.offsetWidth, h = c.el.offsetHeight, l = -w * .25, rr = TW - w * .75, b = TH - h * .8;
        if (c.x < l) { c.x = l; c.vx = Math.abs(c.vx) * .6 } if (c.x > rr) { c.x = rr; c.vx = -Math.abs(c.vx) * .6 } if (c.y < -40) { c.y = -40; c.vy = Math.abs(c.vy) * .6 } if (c.y > b) { c.y = b; c.vy = -Math.abs(c.vy) * .6 }
      }
      draw(c);
    }
  });
  $('#deal').addEventListener('click', () => { if (!killed) deal(calm) });

  // ---------- switches ----------
  const daily = $('#daily'), tape = $('#tape'); let timers = [];
  const print = (lines, gap) => { timers.forEach(clearTimeout); tape.replaceChildren(); timers = lines.map((l, i) => setTimeout(() => { if (killed) return; const p = document.createElement('p'); p.textContent = l; tape.append(p) }, i * gap)) };
  daily.addEventListener('click', () => { if (killed) return; const on = daily.getAttribute('aria-checked') !== 'true'; daily.setAttribute('aria-checked', on); print(on ? ['08:00  read public pages', '08:01  wrote today\u2019s brief', '08:01  made a backup, then test-restored it', 'Claude plan used: none', 'Posted, sent or spent: nothing'] : ['Off. Nothing runs.'], calm ? 0 : 420) });
  const halt = $('#halt'), resume = $('#resume'), kills = $$('[data-kill]');
  const setKill = on => {
    killed = on; root.classList.toggle('killed', on); halt.hidden = !on; kills.forEach(b => b.setAttribute('aria-pressed', on));
    if (on) { video.pause(); cards.forEach(c => { c.held = false; c.el.classList.remove('up') }); timers.forEach(clearTimeout) } else { prev = performance.now(); if (dealt && !calm) video.play().catch(() => {}); requestAnimationFrame(loop) }
  };
  let opener = null; kills.forEach(b => b.addEventListener('click', () => { if (!killed) { opener = b; setKill(true); resume.focus({ preventScroll: true }) } }));
  let hold = 0, holding = false;
  const sign = now => { if (!holding) { hold = 0; resume.style.setProperty('--h', 0); return } hold = clamp((now - holding) / 1100); resume.style.setProperty('--h', hold); if (hold >= 1) { holding = false; resume.style.setProperty('--h', 0); setKill(false); opener?.focus({ preventScroll: true }) } else requestAnimationFrame(sign) };
  const down = () => { if (!holding) { holding = performance.now(); requestAnimationFrame(sign) } }, up = () => { holding = false };
  resume.addEventListener('pointerdown', down); ['pointerup', 'pointerleave', 'pointercancel', 'blur'].forEach(n => resume.addEventListener(n, up));
  resume.addEventListener('keydown', e => { if (e.key === ' ' || e.key === 'Enter') { e.preventDefault(); down() } }); resume.addEventListener('keyup', up); resume.addEventListener('contextmenu', e => e.preventDefault());

  // ---------- install ----------
  const tabs = $$('.tabs button'), pick = i => { tabs.forEach((b, k) => { b.setAttribute('aria-selected', k === i); b.tabIndex = k === i ? 0 : -1 }); $('#cmds').setAttribute('aria-labelledby', tabs[i].id); $$('#cmds [data-nix]').forEach(c => { c.dataset.win ??= c.textContent; c.textContent = i ? c.dataset.nix : c.dataset.win }) };
  tabs.forEach((b, i) => { b.addEventListener('click', () => pick(i)); b.addEventListener('keydown', e => { if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') { pick(1 - i); tabs[1 - i].focus() } }) });
  if (!/Win/i.test(navigator.userAgentData?.platform || navigator.platform || navigator.userAgent)) pick(1);
  $$('.code button').forEach(b => b.addEventListener('click', async () => {
    const c = b.previousElementSibling;
    try { await navigator.clipboard.writeText(c.textContent); b.textContent = 'Copied'; b.classList.add('done') } catch { getSelection().selectAllChildren(c); b.textContent = 'Selected' }
    setTimeout(() => { b.textContent = 'Copy'; b.classList.remove('done') }, 1600);
  }));

  // ---------- the loop ----------
  let prev = performance.now();
  const loop = now => {
    if (killed) return;
    const dt = Math.min(.05, (now - prev) / 1000); prev = now; clock += dt;
    for (const [el, fn] of jobs) if (seen.get(el)) fn(clock, dt);
    stretchAll(); requestAnimationFrame(loop);
  };
  const start = () => { fit(); check() };
  start(); document.fonts?.ready.then(start); let rs; addEventListener('resize', () => { clearTimeout(rs); rs = setTimeout(() => { start(); if (dealt) deal(true) }, 120) });
  requestAnimationFrame(loop);
})();

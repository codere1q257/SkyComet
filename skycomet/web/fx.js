/* Arka plan yıldız alanı (çalışırken ışık hızı), imleç ışığı ve açılış animasyonu. */
(() => {
  const calm = () => document.body.classList.contains('calm');

  // ------------------------------------------------------------ yıldızlar --
  const sky = document.getElementById('sky');
  const g = sky.getContext('2d');
  let W = 0;
  let H = 0;
  let stars = [];
  let warp = 0;
  let warpTarget = 0;
  let shooting = [];
  const mouse = { x: 0.5, y: 0.5 };
  const size = () => {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    W = sky.width = innerWidth * dpr;
    H = sky.height = innerHeight * dpr;
    stars = Array.from({ length: Math.min(900, Math.floor((innerWidth * innerHeight) / 2200)) }, () => ({
      x: (Math.random() - 0.5) * W * 2, y: (Math.random() - 0.5) * H * 2, z: Math.random() * W, hue: 200 + Math.random() * 15, sat: Math.random() < 0.7 ? 10 : 70,
    }));
  };
  addEventListener('resize', size);
  size();
  addEventListener('mousemove', (e) => {
    mouse.x = e.clientX / innerWidth;
    mouse.y = e.clientY / innerHeight;
    const glow = document.getElementById('glow');
    if (glow) glow.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`;
  });
  let last = performance.now();
  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000);
    last = now;
    warp += (warpTarget - warp) * Math.min(1, dt * 2);
    g.fillStyle = `rgba(0, 0, 0, ${0.35 + (1 - warp) * 0.6})`;
    g.fillRect(0, 0, W, H);
    const cx = W / 2 + (mouse.x - 0.5) * W * 0.06;
    const cy = H / 2 + (mouse.y - 0.5) * H * 0.06;
    const speed = calm() ? 0.2 : 18 + warp * 900;
    for (const s of stars) {
      const pz = s.z;
      s.z -= speed * dt * 10;
      if (s.z <= 1) { s.z = W; s.x = (Math.random() - 0.5) * W * 2; s.y = (Math.random() - 0.5) * H * 2; continue; }
      const k = 260 / s.z;
      const x = cx + s.x * k * 0.5;
      const y = cy + s.y * k * 0.5;
      if (x < 0 || y < 0 || x > W || y > H) continue;
      const r = Math.max(0.3, (1 - s.z / W) * 2.4);
      const a = Math.min(1, (1 - s.z / W) * 1.4);
      g.strokeStyle = g.fillStyle = `hsla(${s.hue}, ${s.sat}%, ${82 + warp * 12}%, ${a * 0.85})`;
      if (warp > 0.05) {
        const pk = 260 / pz;
        g.lineWidth = r;
        g.beginPath();
        g.moveTo(cx + s.x * pk * 0.5, cy + s.y * pk * 0.5);
        g.lineTo(x, y);
        g.stroke();
      } else {
        g.beginPath();
        g.arc(x, y, r, 0, 6.283);
        g.fill();
      }
    }
    // kayan yıldızlar
    if (!calm() && Math.random() < dt * 0.25) shooting.push({ x: Math.random() * W, y: Math.random() * H * 0.4, vx: -(400 + Math.random() * 600), vy: 200 + Math.random() * 200, life: 1 });
    shooting = shooting.filter((s) => s.life > 0);
    for (const s of shooting) {
      s.x += s.vx * dt * 2; s.y += s.vy * dt * 2; s.life -= dt * 1.2;
      const grad = g.createLinearGradient(s.x, s.y, s.x - s.vx * 0.25, s.y - s.vy * 0.25);
      grad.addColorStop(0, `rgba(255,255,255,${s.life})`);
      grad.addColorStop(1, 'rgba(169,226,255,0)');
      g.strokeStyle = grad; g.lineWidth = 2;
      g.beginPath(); g.moveTo(s.x, s.y); g.lineTo(s.x - s.vx * 0.25, s.y - s.vy * 0.25); g.stroke();
    }
    requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
  window.SKY = { warp: (on) => { warpTarget = on ? 0.35 : 0; }, burst: () => { warp = 1; } };

  // --------------------------------------------------------------- açılış --
  window.BOOT = function boot(checks, done) {
    const root = document.getElementById('boot');
    const c = document.getElementById('bootfx');
    const x = c.getContext('2d');
    const dpr = Math.min(devicePixelRatio || 1, 2);
    c.width = innerWidth * dpr;
    c.height = innerHeight * dpr;
    const w = c.width;
    const h = c.height;
    // Hedef: "SKYCOMET" harflerinin pikselleri
    const off = document.createElement('canvas');
    off.width = w; off.height = h;
    const o = off.getContext('2d');
    const fs = Math.min(w / 6.2, 190 * dpr);
    o.font = `900 ${fs}px "Segoe UI Variable", "Segoe UI", sans-serif`;
    o.textAlign = 'center'; o.textBaseline = 'middle';
    o.fillStyle = '#fff';
    o.fillText('SKYCOMET', w / 2, h / 2 - 20 * dpr);
    const data = o.getImageData(0, 0, w, h).data;
    const targets = [];
    const step = Math.max(4, Math.round(5 * dpr));
    for (let yy = 0; yy < h; yy += step) for (let xx = 0; xx < w; xx += step) if (data[(yy * w + xx) * 4 + 3] > 128) targets.push([xx, yy]);
    const parts = targets.map(([tx, ty]) => ({ x: -100, y: h + 100, tx, ty, d: Math.random() * 0.9, hue: 195 + (tx / w) * 20, l: 70 + Math.random() * 25 }));
    const start = performance.now();
    let finished = false;
    const comet = { x: -0.1 * w, y: 1.1 * h };
    function draw(now) {
      if (finished) return;
      const t = (now - start) / 1000;
      x.globalCompositeOperation = 'source-over';
      x.fillStyle = 'rgba(0,0,0,0.3)';
      x.fillRect(0, 0, w, h);
      x.globalCompositeOperation = 'lighter';
      // 0-0.9 sn: kuyruklu yıldız çapraz geçer
      if (t < 1.0) {
        const p = Math.min(1, t / 0.9);
        comet.x = -0.1 * w + p * 0.6 * w;
        comet.y = 1.1 * h - p * 0.62 * h;
        for (let i = 0; i < 30; i += 1) {
          const k = i / 30;
          x.fillStyle = `hsla(200, ${30 + k * 50}%, ${90 - k * 25}%, ${(1 - k) * 0.55})`;
          x.beginPath();
          x.arc(comet.x - k * 0.25 * w * 0.6, comet.y + k * 0.25 * h * 0.62, (1 - k) * 18 * dpr, 0, 6.283);
          x.fill();
        }
        const grd = x.createRadialGradient(comet.x, comet.y, 0, comet.x, comet.y, 60 * dpr);
        grd.addColorStop(0, '#fff'); grd.addColorStop(0.3, 'rgba(169,226,255,.8)'); grd.addColorStop(1, 'rgba(169,226,255,0)');
        x.fillStyle = grd; x.beginPath(); x.arc(comet.x, comet.y, 60 * dpr, 0, 6.283); x.fill();
        for (const q of parts) { q.x = comet.x; q.y = comet.y; }
      } else {
        // patlar ve harflere dönüşür
        const p = t - 1.0;
        if (p < 0.08) { x.fillStyle = `rgba(230,245,255,${0.45 - p * 5})`; x.fillRect(0, 0, w, h); }
        for (const q of parts) {
          const k = Math.max(0, Math.min(1, (p - q.d * 0.5) / 1.1));
          const e = 1 - (1 - k) ** 3;
          const swirl = (1 - e) * 220 * dpr;
          const ang = q.d * 20 + p * 3;
          const px = comet.x + (q.tx - comet.x) * e + Math.cos(ang) * swirl;
          const py = comet.y + (q.ty - comet.y) * e + Math.sin(ang) * swirl;
          const tw = 0.6 + 0.4 * Math.sin(t * 6 + q.d * 30);
          x.fillStyle = `hsla(${q.hue}, ${55 - e * 35}%, ${q.l}%, ${0.45 + e * 0.55 * tw})`;
          x.fillRect(px, py, step * 0.7, step * 0.7);
        }
      }
      requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
    SFX.boot();
    // yazılar ve denetimler
    const sub = document.getElementById('bootSub');
    const list = document.getElementById('bootChecks');
    const say = 'sistemler çevrimiçi';
    let n = 0;
    setTimeout(function type() {
      sub.textContent = say.slice(0, ++n);
      if (n < say.length) setTimeout(type, 38);
    }, 1500);
    let shown = 0;
    const showCheck = () => {
      const all = checks();
      while (shown < all.length) {
        const [name, value, warn] = all[shown++];
        const li = document.createElement('li');
        li.innerHTML = `<span>${MD.esc(name)}</span><b class="${warn ? 'warn' : ''}">${MD.esc(value)}</b>`;
        li.style.animationDelay = `${shown * 0.05}s`;
        list.append(li);
        SFX.tick();
      }
    };
    const timer = setInterval(showCheck, 220);
    const finish = () => {
      if (finished) return;
      finished = true;
      clearInterval(timer);
      root.classList.add('out');
      SKY.burst();
      setTimeout(() => root.remove(), 900);
      done();
    };
    document.getElementById('bootSkip').onclick = finish;
    root.addEventListener('dblclick', finish);
    setTimeout(finish, 3600);
  };
})();

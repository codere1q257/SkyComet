/* SkyComet amblemi: dönen kesik halkalar, keskin dört köşeli enerji çekirdeği ve açılı ışık kuyruğu.
   Yüz yok; durum renk, hız ve titreşimle anlatılır. Konuşurken halkalar ses düzeyiyle dalgalanır. */
(() => {
  const STATES = {
    bekle: { hue: 200, sat: 70, light: 82, speed: 0.6, tail: 1, glow: 0.7, pulse: 0.15 },
    dinle: { hue: 195, sat: 90, light: 75, speed: 0.9, tail: 0.6, glow: 0.9, pulse: 0.5 },
    dusun: { hue: 205, sat: 95, light: 70, speed: 2.6, tail: 0.8, glow: 1, pulse: 0.35 },
    calis: { hue: 32, sat: 95, light: 62, speed: 3.6, tail: 1.6, glow: 1.25, pulse: 0.45 },
    konus: { hue: 198, sat: 85, light: 78, speed: 1.2, tail: 1, glow: 1, pulse: 0.2 },
    sor: { hue: 44, sat: 95, light: 62, speed: 0.7, tail: 0.6, glow: 0.95, pulse: 0.8 },
    bitti: { hue: 160, sat: 70, light: 70, speed: 1.6, tail: 1.3, glow: 1.2, pulse: 0.3 },
    hata: { hue: 356, sat: 90, light: 58, speed: 4.2, tail: 0.4, glow: 0.8, pulse: 1 },
  };
  const lerp = (a, b, k) => a + (b - a) * k;
  const lerpHue = (a, b, k) => { const d = ((b - a + 540) % 360) - 180; return a + d * k; };

  class Comet {
    constructor(canvas, { scale = 1, sparks = true } = {}) {
      this.c = canvas;
      this.g = canvas.getContext('2d');
      this.scale = scale;
      this.sparksOn = sparks;
      this.state = 'bekle';
      this.p = { ...STATES.bekle };
      this.t = Math.random() * 10;
      this.parts = [];
      this.flash = 0;
      this.level = 0;
      this.amp = 0;
      this.shake = 0;
      this.dpr = Math.min(devicePixelRatio || 1, 2);
      this.fit();
      this.last = performance.now();
      this.loop = this.loop.bind(this);
      requestAnimationFrame(this.loop);
    }

    fit() {
      const r = this.c.getBoundingClientRect();
      this.c.width = Math.max(40, r.width || this.c.width) * this.dpr;
      this.c.height = Math.max(40, r.height || this.c.height) * this.dpr;
      this.W = this.c.width;
      this.H = this.c.height;
    }

    set(name) {
      if (!STATES[name] || name === this.state) return;
      this.state = name;
      if (name === 'bitti') this.flash = 1;
      if (name === 'hata') this.shake = 1;
    }

    loop(now) {
      const dt = Math.min(0.05, (now - this.last) / 1000);
      this.last = now;
      if (this.c.isConnected && this.c.offsetParent !== null) this.draw(dt);
      requestAnimationFrame(this.loop);
    }

    col(a, dl = 0, dh = 0) {
      const p = this.p;
      return `hsla(${p.hue + dh}, ${p.sat}%, ${Math.min(98, p.light + dl)}%, ${a})`;
    }

    draw(dt) {
      const { g, W, H } = this;
      const s = this.scale * this.dpr;
      const target = STATES[this.state];
      const k = Math.min(1, dt * 3.5);
      for (const key of Object.keys(target)) this.p[key] = key === 'hue' ? lerpHue(this.p[key], target[key], k) : lerp(this.p[key], target[key], k);
      const p = this.p;
      this.t += dt * p.speed;
      this.amp = lerp(this.amp, this.state === 'konus' ? Math.max(this.level, 0.2 + 0.2 * Math.abs(Math.sin(this.t * 7))) : this.level, Math.min(1, dt * 14));
      this.flash = Math.max(0, this.flash - dt * 1.4);
      this.shake = Math.max(0, this.shake - dt * 1.6);
      const calm = document.body.classList.contains('calm');

      g.clearRect(0, 0, W, H);
      const cx = W * 0.56 + (this.shake ? (Math.random() - 0.5) * 8 * s * this.shake : 0);
      const cy = H * 0.47;
      const R = Math.min(W, H) * 0.16;
      const pulse = 1 + Math.sin(this.t * 3) * 0.04 * p.pulse + this.amp * 0.12;

      // ---- ışık kuyruğu: açılı ince çizgiler
      g.globalCompositeOperation = 'lighter';
      if (!calm || this.parts.length < 30) {
        const n = calm ? 1 : Math.round(2 + p.tail * 3);
        for (let i = 0; i < n; i += 1) {
          const off = (Math.random() - 0.5) * R * 1.3;
          this.parts.push({ d: 0, off, v: (220 + Math.random() * 380) * s * p.tail, len: (40 + Math.random() * 120) * s * p.tail, life: 1, w: (0.6 + Math.random() * 1.6) * s });
        }
      }
      const ang = Math.PI * 0.79; // sol-aşağı
      const ux = Math.cos(ang);
      const uy = Math.sin(ang);
      const nx = -uy;
      const ny = ux;
      this.parts = this.parts.filter((q) => q.life > 0);
      for (const q of this.parts) {
        q.d += q.v * dt;
        q.life -= dt * 0.9;
        const x0 = cx + ux * (R * 0.6 + q.d) + nx * q.off;
        const y0 = cy + uy * (R * 0.6 + q.d) + ny * q.off;
        const grd = g.createLinearGradient(x0, y0, x0 + ux * q.len, y0 + uy * q.len);
        grd.addColorStop(0, this.col(0.55 * q.life * p.glow, 10));
        grd.addColorStop(1, this.col(0));
        g.strokeStyle = grd;
        g.lineWidth = q.w;
        g.beginPath(); g.moveTo(x0, y0); g.lineTo(x0 + ux * q.len, y0 + uy * q.len); g.stroke();
      }
      if (this.parts.length > 260) this.parts.splice(0, this.parts.length - 260);

      // ---- geniş hale
      const halo = g.createRadialGradient(cx, cy, 0, cx, cy, R * 3.6 * pulse);
      halo.addColorStop(0, this.col(0.28 * p.glow + this.flash * 0.4, 10));
      halo.addColorStop(0.35, this.col(0.08 * p.glow));
      halo.addColorStop(1, this.col(0));
      g.fillStyle = halo;
      g.beginPath(); g.arc(cx, cy, R * 3.6 * pulse, 0, 6.283); g.fill();

      // ---- kesik halkalar (eğik yörüngeler)
      g.globalCompositeOperation = 'source-over';
      const rings = [
        { r: 1.65, tilt: 0.32, rot: 0.5, segs: 3, gap: 0.5, w: 1.4 },
        { r: 2.15, tilt: 0.22, rot: -0.32, segs: 5, gap: 0.35, w: 1 },
        { r: 2.7, tilt: 0.16, rot: 0.2, segs: 2, gap: 1.2, w: 0.8 },
      ];
      rings.forEach((ring, idx) => {
        g.save();
        g.translate(cx, cy);
        g.rotate(-0.42 + idx * 0.18);
        g.scale(1, ring.tilt + 0.08);
        const rr = R * ring.r * (1 + this.amp * 0.08 * (idx + 1));
        const base = this.t * ring.rot;
        g.lineWidth = ring.w * s * 1.4;
        for (let i = 0; i < ring.segs; i += 1) {
          const a0 = base + (i / ring.segs) * 6.283;
          const a1 = a0 + (6.283 / ring.segs) - ring.gap;
          g.strokeStyle = this.col(0.55 - idx * 0.12, 8);
          g.beginPath(); g.arc(0, 0, rr, a0, a1); g.stroke();
        }
        // yörüngede taşınan nokta
        const ma = base * 2.2 + idx;
        g.fillStyle = this.col(0.95, 15);
        g.beginPath(); g.arc(Math.cos(ma) * rr, Math.sin(ma) * rr, 2.2 * s, 0, 6.283); g.fill();
        g.restore();
      });

      // ---- ölçek çizgileri (iç kadran)
      g.save();
      g.translate(cx, cy);
      g.rotate(-this.t * 0.25);
      for (let i = 0; i < 48; i += 1) {
        const a = (i / 48) * 6.283;
        const long = i % 6 === 0;
        const r0 = R * 1.18;
        const r1 = R * (long ? 1.34 : 1.25);
        g.strokeStyle = this.col(long ? 0.5 : 0.18, 5);
        g.lineWidth = (long ? 1.4 : 0.8) * s;
        g.beginPath(); g.moveTo(Math.cos(a) * r0, Math.sin(a) * r0); g.lineTo(Math.cos(a) * r1, Math.sin(a) * r1); g.stroke();
      }
      g.restore();

      // ---- çekirdek: keskin dört köşeli yıldız
      const star = (size, inner, rot) => {
        g.beginPath();
        for (let i = 0; i < 8; i += 1) {
          const a = rot + (i / 8) * 6.283 - Math.PI / 2;
          const r = i % 2 === 0 ? size : size * inner;
          const x = cx + Math.cos(a) * r;
          const y = cy + Math.sin(a) * r;
          if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
        }
        g.closePath();
      };
      const rot = Math.sin(this.t * 0.6) * 0.08;
      g.shadowColor = this.col(1, 10);
      g.shadowBlur = 36 * s * p.glow;
      g.fillStyle = '#f2f9ff';
      star(R * 1.05 * pulse, 0.3, rot);
      g.fill();
      g.shadowBlur = 0;
      g.fillStyle = '#020306';
      star(R * 0.52 * pulse, 0.3, rot);
      g.fill();
      // iç enerji noktası
      const core = g.createRadialGradient(cx, cy, 0, cx, cy, R * 0.32);
      core.addColorStop(0, '#ffffff');
      core.addColorStop(0.4, this.col(1, 5));
      core.addColorStop(1, this.col(0));
      g.globalCompositeOperation = 'lighter';
      g.fillStyle = core;
      g.beginPath(); g.arc(cx, cy, R * 0.32 * (1 + this.amp * 0.5), 0, 6.283); g.fill();

      // ---- tamamlandı / hata: genişleyen şok halkası
      if (this.flash > 0 || this.shake > 0) {
        const f = Math.max(this.flash, this.shake);
        g.strokeStyle = this.col(f * 0.8, 10);
        g.lineWidth = 2 * s * f;
        g.beginPath(); g.arc(cx, cy, R * (1.2 + (1 - f) * 3), 0, 6.283); g.stroke();
      }
      // çalışırken kıvılcım
      if (this.sparksOn && this.state === 'calis' && !calm && Math.random() < 0.6) {
        const a = Math.random() * 6.283;
        const r = R * (1.1 + Math.random() * 0.6);
        g.fillStyle = this.col(0.9, 15);
        g.fillRect(cx + Math.cos(a) * r, cy + Math.sin(a) * r, 1.6 * s, 1.6 * s);
      }
      g.globalCompositeOperation = 'source-over';
    }
  }
  window.Comet = Comet;
})();

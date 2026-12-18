/* Ses efektleri: dosya yok, hepsi Web Audio ile anında sentezlenir. */
(() => {
  let ctx = null;
  let master = null;
  const enabled = () => localStorage.getItem('sky.sfx') !== '0';
  const ac = () => {
    if (!ctx) {
      ctx = new (window.AudioContext || window.webkitAudioContext)();
      master = ctx.createGain();
      master.gain.value = 0.32;
      const comp = ctx.createDynamicsCompressor();
      master.connect(comp).connect(ctx.destination);
    }
    if (ctx.state === 'suspended') ctx.resume();
    return ctx;
  };
  function tone({ f = 440, f2 = null, t = 0.15, type = 'sine', g = 0.5, at = 0, q = 0 }) {
    const c = ac();
    const o = c.createOscillator();
    const v = c.createGain();
    const start = c.currentTime + at;
    o.type = type;
    o.frequency.setValueAtTime(f, start);
    if (f2) o.frequency.exponentialRampToValueAtTime(f2, start + t);
    v.gain.setValueAtTime(0.0001, start);
    v.gain.exponentialRampToValueAtTime(g, start + 0.012);
    v.gain.exponentialRampToValueAtTime(0.0001, start + t);
    let node = o;
    if (q) {
      const bq = c.createBiquadFilter();
      bq.type = 'lowpass';
      bq.frequency.value = q;
      node = o.connect(bq);
    }
    node.connect(v).connect(master);
    o.start(start);
    o.stop(start + t + 0.05);
  }
  function noise({ t = 0.6, g = 0.25, from = 400, to = 4000, at = 0 }) {
    const c = ac();
    const buf = c.createBuffer(1, c.sampleRate * t, c.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < d.length; i += 1) d[i] = Math.random() * 2 - 1;
    const src = c.createBufferSource();
    src.buffer = buf;
    const bp = c.createBiquadFilter();
    bp.type = 'bandpass';
    bp.Q.value = 1.2;
    const start = c.currentTime + at;
    bp.frequency.setValueAtTime(from, start);
    bp.frequency.exponentialRampToValueAtTime(to, start + t);
    const v = c.createGain();
    v.gain.setValueAtTime(0.0001, start);
    v.gain.exponentialRampToValueAtTime(g, start + t * 0.4);
    v.gain.exponentialRampToValueAtTime(0.0001, start + t);
    src.connect(bp).connect(v).connect(master);
    src.start(start);
  }
  const FX = {
    boot() {
      noise({ t: 1.4, g: 0.35, from: 200, to: 6000 });
      [196, 294, 392, 587, 784].forEach((f, i) => tone({ f, t: 1.6 - i * 0.15, type: 'triangle', g: 0.18, at: 0.6 + i * 0.09 }));
      tone({ f: 60, f2: 40, t: 1.2, type: 'sine', g: 0.6, at: 0.55 });
    },
    send() { tone({ f: 520, f2: 1240, t: 0.14, type: 'triangle', g: 0.3 }); noise({ t: 0.25, g: 0.08, from: 2000, to: 8000 }); },
    tick() { tone({ f: 1500, t: 0.04, type: 'square', g: 0.05, q: 3000 }); },
    tool() { tone({ f: 340, t: 0.07, type: 'square', g: 0.08, q: 1800 }); tone({ f: 680, t: 0.07, type: 'square', g: 0.06, at: 0.06, q: 2400 }); },
    ok() { [784, 1175].forEach((f, i) => tone({ f, t: 0.18, type: 'sine', g: 0.16, at: i * 0.07 })); },
    bad() { tone({ f: 180, f2: 90, t: 0.3, type: 'sawtooth', g: 0.12, q: 900 }); },
    done() { [523, 659, 784, 1047].forEach((f, i) => tone({ f, t: 0.5, type: 'triangle', g: 0.13, at: i * 0.07 })); },
    alert() { [880, 660, 880].forEach((f, i) => tone({ f, t: 0.13, type: 'square', g: 0.07, at: i * 0.15, q: 2500 })); },
    open() { tone({ f: 300, f2: 600, t: 0.12, type: 'sine', g: 0.15 }); },
    close() { tone({ f: 600, f2: 300, t: 0.12, type: 'sine', g: 0.12 }); },
    mic() { tone({ f: 660, f2: 990, t: 0.12, type: 'sine', g: 0.2 }); },
  };
  window.SFX = new Proxy(FX, { get: (o, k) => (...a) => { if (enabled() && o[k]) try { o[k](...a); } catch { /* ses yok */ } } });
  window.SFX_ENABLE = (on) => localStorage.setItem('sky.sfx', on ? '1' : '0');
})();

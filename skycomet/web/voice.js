/* Sesli konuşma: tarayıcının Türkçe ses tanıması ve sesli okuma. Anahtar gerekmez. */
(() => {
  const Rec = window.SpeechRecognition || window.webkitSpeechRecognition;
  let rec = null;
  let listening = false;
  let voice = null;
  const pickVoice = () => {
    const all = speechSynthesis.getVoices();
    voice = all.find((v) => /tr/i.test(v.lang) && /natural|online|neural/i.test(v.name))
      || all.find((v) => /tr/i.test(v.lang)) || null;
  };
  if ('speechSynthesis' in window) {
    pickVoice();
    speechSynthesis.onvoiceschanged = pickVoice;
  }

  const clean = (text) => String(text || '')
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, 'bağlantı')
    .replace(/[*#>|_~]/g, ' ')
    .replace(/[A-Z]:\\[^\s]+/g, 'dosya yolu')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 1200);

  window.Voice = {
    supported: Boolean(Rec),
    get listening() { return listening; },
    listen({ onInterim, onFinal, onEnd }) {
      if (!Rec) { onEnd?.('Bu tarayıcı ses tanımayı desteklemiyor (Chrome ya da Edge kullan).'); return; }
      speechSynthesis.cancel();
      rec = new Rec();
      rec.lang = 'tr-TR';
      rec.interimResults = true;
      rec.continuous = false;
      rec.maxAlternatives = 1;
      let finalText = '';
      rec.onresult = (e) => {
        let interim = '';
        for (let i = e.resultIndex; i < e.results.length; i += 1) {
          if (e.results[i].isFinal) finalText += e.results[i][0].transcript;
          else interim += e.results[i][0].transcript;
        }
        onInterim?.(finalText + interim);
      };
      rec.onerror = (e) => { listening = false; onEnd?.(e.error === 'not-allowed' ? 'Mikrofon izni verilmedi.' : e.error === 'no-speech' ? '' : `Ses tanıma: ${e.error}`); };
      rec.onend = () => {
        listening = false;
        if (finalText.trim()) onFinal?.(finalText.trim());
        onEnd?.('');
      };
      listening = true;
      rec.start();
    },
    stop() { try { rec?.stop(); } catch { /* yok */ } listening = false; },
    speak(text, { onLevel, onEnd } = {}) {
      const said = clean(text);
      if (!said || !('speechSynthesis' in window)) { onEnd?.(); return; }
      speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(said);
      u.lang = 'tr-TR';
      if (voice) u.voice = voice;
      u.rate = 1.04;
      u.pitch = 1.02;
      let timer = null;
      u.onstart = () => { timer = setInterval(() => onLevel?.(0.25 + Math.random() * 0.6), 90); };
      u.onboundary = () => onLevel?.(0.9);
      const end = () => { clearInterval(timer); onLevel?.(0); onEnd?.(); };
      u.onend = end;
      u.onerror = end;
      speechSynthesis.speak(u);
    },
    hush() { if ('speechSynthesis' in window) speechSynthesis.cancel(); },
  };
})();

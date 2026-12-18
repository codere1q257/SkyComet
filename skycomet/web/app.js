/* SkyComet arayüzü: olay akışı, kartlar, paneller, komut paleti, ses. */
(() => {
  const $ = (s, r = document) => r.querySelector(s);
  const el = (tag, cls, html) => { const n = document.createElement(tag); if (cls) n.className = cls; if (html != null) n.innerHTML = html; return n; };
  const esc = MD.esc;
  const S = { ws: null, chat: '', busy: false, settings: {}, chats: [], ai: null, tools: {}, images: [], live: false, replay: false, status: null, lastAnswer: '', spoken: false };

  const STATE_TEXT = { bekle: 'hazır', dinle: 'dinliyor…', dusun: 'düşünüyor…', calis: 'kod çalıştırıyor…', konus: 'konuşuyor…', sor: 'yanıt bekliyor', bitti: 'tamamlandı', hata: 'sorun çıktı' };
  const MODES = { siki: ['shieldLock', 'Sıkı', 'her adımı sorar'], normal: ['shield', 'Normal', 'riskli adımları sorar'], tam: ['bolt', 'Tam yetki', 'yalnız ağır adımları sorar'], plan: ['compass', 'Plan', 'yalnız okur, plan yapar'] };
  const ENGINES = { otomatik: 'Otomatik', 'gemini-web': 'Gemini (tarayıcı)', 'github-models': 'GitHub Models', 'gemini-api': 'Gemini API' };
  const CHIPS = [
    ['pulse', 'Bilgisayarımı hızlandır', 'bilgisayarımı yavaşlatan şeyleri bul ve hangilerini temizleyebileceğimizi söyle'],
    ['chart', 'Masaüstü raporu', 'masaüstümdeki dosyaları türüne göre say ve en büyük 10 dosyayı tablo olarak göster'],
    ['globe', 'İnternetten araştır', 'bugün teknoloji dünyasında öne çıkan 5 haberi bul ve kısaca özetle'],
    ['table', 'Excel oluştur', 'bu ayın günlerini ve hafta günlerini içeren biçimli bir Excel takvimi yap ve aç'],
    ['image', 'Duvar kâğıdı çiz', 'uzay temalı neon bir kuyruklu yıldız görseli üret ve duvar kâğıdı yap'],
    ['chip', 'Sistem özeti', 'bilgisayarımın işlemci, ekran kartı, bellek ve disk durumunu özetle'],
  ];

  // ---------------------------------------------------------------- araçlar --
  async function api(path, opts = {}) {
    const r = await fetch(path, { headers: { 'Content-Type': 'application/json' }, ...opts, body: opts.body ? JSON.stringify(opts.body) : undefined });
    return r.json();
  }
  function toast(text, ms = 3800) {
    const t = el('div', 'toast', esc(text));
    $('#toasts').append(t);
    setTimeout(() => { t.style.transition = 'opacity .4s, transform .4s'; t.style.opacity = '0'; t.style.transform = 'translateX(40px)'; setTimeout(() => t.remove(), 450); }, ms);
  }
  const stream = $('#stream');
  const log = $('#log');
  let stick = true;
  stream.addEventListener('scroll', () => { stick = stream.scrollHeight - stream.scrollTop - stream.clientHeight < 120; });
  const down = (force) => { if (force || stick) requestAnimationFrame(() => { stream.scrollTop = stream.scrollHeight; }); };
  const sound = (name) => { if (!S.replay) SFX[name](); };

  // ---------------------------------------------------------------- karakter --
  let hero = null;
  let avatar = null;
  function setState(state) {
    hero?.set(state);
    avatar?.set(state);
    document.body.className = document.body.className.replace(/\bstate-\w+/g, '').trim() + ` state-${state}`;
    if (S.settings.animasyon === 'sakin') document.body.classList.add('calm');
    $('#stateText').textContent = STATE_TEXT[state] || state;
    const colors = { calis: 'var(--orange)', hata: 'var(--red)', sor: 'var(--gold)', bitti: 'var(--green)', dinle: 'var(--pink)', dusun: 'var(--violet)' };
    document.documentElement.style.setProperty('--accent', colors[state] || 'var(--cyan)');
    if (!S.replay) SKY.warp(state === 'calis' || state === 'dusun');
  }

  // ------------------------------------------------------------------- akış --
  function hideHero() { $('#hero').classList.add('gone'); }
  function aiBubble() {
    if (S.ai) return S.ai;
    const m = el('div', 'msg ai', '<div class="who"></div><div class="body"><div class="md"></div></div>');
    log.append(m);
    S.ai = { node: m, md: $('.md', m), text: '' };
    return S.ai;
  }
  function closeBubble() {
    if (S.ai) {
      S.ai.md.classList.remove('caret');
      if (!S.ai.text.trim()) S.ai.node.remove();
    }
    S.ai = null;
  }
  function addCopy(root) {
    root.querySelectorAll('.copy').forEach((b) => {
      b.onclick = (e) => {
        e.stopPropagation();
        const code = b.closest('pre, .tool')?.querySelector('code, pre.code')?.innerText || '';
        navigator.clipboard.writeText(code);
        b.textContent = 'Kopyalandı ✓';
        setTimeout(() => { b.textContent = 'Kopyala'; }, 1400);
      };
    });
  }

  const handlers = {
    hello(e) {
      S.settings = e.settings;
      S.chats = e.chats;
      S.busy = e.busy;
      $('#ver').textContent = `v${e.version}`;
      renderChats();
      applySettings();
      setBusy(e.busy);
      if (e.chat && !S.chat) openChat(e.chat);
    },
    chat(e) { S.chat = e.id; },
    chats(e) { S.chats = e.items; renderChats(); },
    user(e) {
      hideHero();
      closeBubble();
      const m = el('div', 'msg user');
      m.textContent = e.text;
      for (const img of e.images || []) { const i = el('img'); i.src = img.startsWith('data:') ? img : ''; if (i.src) m.append(i); }
      log.append(m);
      if (e.chat) S.chat = e.chat;
      $('#chatTitle').textContent = S.chats.find((c) => c.id === S.chat)?.baslik || e.text.slice(0, 60);
      down(true);
    },
    state(e) { setState(e.state); },
    engine(e) {
      log.append(el('div', 'engine-tag', `— ${esc(e.name)} —`));
      $('#enginePill span').textContent = e.name;
    },
    delta(e) {
      if (!e.text) { if (S.ai) { S.ai.node.remove(); S.ai = null; } return; }  // akan taslak; yerine not ya da kart gelir
      const b = aiBubble();
      b.text = e.text;
      b.md.innerHTML = MD.render(e.text);
      b.md.classList.toggle('caret', S.busy && !S.replay);
      addCopy(b.md);
      down();
    },
    note(e) { closeBubble(); log.append(el('div', 'note', esc(e.text))); down(); },
    tool_start(e) {
      closeBubble();
      const t = el('div', 'tool run');
      t.innerHTML = `<div class="tool-head"><span class="lang">${ICON('terminal', 14)}${esc(e.kind)}</span>${e.risk ? `<span class="risk">${ICON('alert', 13)}${e.risk === 'agir' ? 'ağır risk' : 'riskli'}</span>` : ''}<span class="st"><i class="spin"></i><span>çalışıyor</span></span></div>
        <pre class="code"><button class="copy">Kopyala</button><code>${MD.highlight(e.code, e.kind)}</code></pre><pre class="out"></pre>`;
      $('.tool-head', t).onclick = () => t.classList.toggle('fold');
      if (e.code.split('\n').length > 18) t.classList.add('fold');
      log.append(t);
      addCopy(t);
      S.tools[e.id] = t;
      sound('tool');
      down();
    },
    tool_output(e) {
      const t = S.tools[e.id];
      if (!t) return;
      const out = $('.out', t);
      out.textContent = (out.textContent + e.chunk).slice(-30000);
      out.scrollTop = out.scrollHeight;
      down();
    },
    tool_end(e) {
      const t = S.tools[e.id];
      if (!t) return;
      t.classList.remove('run');
      t.classList.add(e.refused ? 'refused' : e.ok ? 'ok' : 'bad');
      const st = $('.st', t);
      st.className = `st ${e.refused ? 'refc' : e.ok ? 'okc' : 'badc'}`;
      st.innerHTML = e.refused ? `${ICON('ban', 13)} reddedildi` : `${ICON(e.ok ? 'check' : 'x', 13)} ${e.ok ? '' : 'hata · '}${(e.ms / 1000).toFixed(1)} sn`;
      sound(e.ok ? 'ok' : 'bad');
    },
    confirm(e) {
      closeBubble();
      const risk = e.risk || {};
      const card = el('div', 'ask');
      card.innerHTML = `<h4>${ICON('alert')} ${esc(e.title || 'Bu adım onayını bekliyor')}</h4><ul>${(risk.nedenler || []).map((n) => `<li>${esc(n)}</li>`).join('')}</ul>
        <pre>${esc((risk.satirlar && risk.satirlar.length ? risk.satirlar.join('\n') : e.code).slice(0, 3000))}</pre>
        <div class="row"><button class="b go">${ICON('check', 15)} Onayla <kbd>Enter</kbd></button><button class="b no">${ICON('x', 15)} Reddet <kbd>Esc</kbd></button></div>`;
      const answer = (v) => { if (card.classList.contains('done')) return; card.classList.add('done'); send({ type: 'answer', id: e.id, value: v }); $('.row', card).innerHTML = v ? '<b style="color:var(--green)">Onaylandı</b>' : '<b style="color:var(--red)">Reddedildi</b>'; document.removeEventListener('keydown', key, true); };
      const key = (k) => { if (k.key === 'Enter' && !k.shiftKey && document.activeElement !== $('#input')) { k.preventDefault(); answer(true); } if (k.key === 'Escape') { k.preventDefault(); k.stopPropagation(); answer(false); } };
      $('.go', card).onclick = () => answer(true);
      $('.no', card).onclick = () => answer(false);
      if (!S.replay) { document.addEventListener('keydown', key, true); sound('alert'); if (S.spoken) Voice.speak('Bu adım için onayını bekliyorum.'); } else card.classList.add('done');
      log.append(card);
      down(true);
    },
    question(e) {
      closeBubble();
      const card = el('div', 'ask q');
      card.innerHTML = `<h4>${ICON('help')} ${esc(e.text)}</h4><div class="row">${(e.options || []).map((o, i) => `<button class="b opt" data-i="${i}">${esc(o)}</button>`).join('')}<input placeholder="Yanıtını yaz…"><button class="b go">Gönder</button></div>`;
      const answer = (v) => { if (card.classList.contains('done')) return; card.classList.add('done'); send({ type: 'answer', id: e.id, value: v }); $('.row', card).innerHTML = `<b>${esc(v)}</b>`; };
      card.querySelectorAll('.opt').forEach((b) => { b.onclick = () => answer(e.options[+b.dataset.i]); });
      $('.go', card).onclick = () => answer($('input', card).value);
      $('input', card).onkeydown = (k) => { if (k.key === 'Enter') answer($('input', card).value); };
      if (S.replay) card.classList.add('done'); else sound('alert');
      log.append(card);
      down(true);
      if (!S.replay) setTimeout(() => $('input', card)?.focus(), 50);
    },
    secret(e) {
      closeBubble();
      const card = el('div', 'ask secret');
      card.innerHTML = `<h4>${ICON('key')} ${esc(e.name)}</h4><p style="margin:0 0 8px;color:var(--mute)">${esc(e.about || 'Gizli bilgi gerekiyor. Şifreli saklanır, yapay zekâya ve çıktıya gitmez.')}</p>
        <div class="row"><input type="password" autocomplete="off" placeholder="Gizli değer"><button class="b go">Kaydet</button><button class="b no">Vazgeç</button></div>`;
      const answer = (v) => { if (card.classList.contains('done')) return; card.classList.add('done'); send({ type: 'answer', id: e.id, value: v }); $('.row', card).innerHTML = v ? '<b style="color:var(--green)">Şifreli kasaya kondu</b>' : '<b>Vazgeçildi</b>'; };
      $('.go', card).onclick = () => answer($('input', card).value);
      $('.no', card).onclick = () => answer('');
      $('input', card).onkeydown = (k) => { if (k.key === 'Enter') answer($('input', card).value); };
      if (S.replay) card.classList.add('done'); else sound('alert');
      log.append(card);
      down(true);
    },
    notice(e) { log.append(el('div', 'notice', esc(e.text))); if (!S.replay) toast(e.text); down(); },
    error(e) { closeBubble(); log.append(el('div', 'error', esc(e.text))); sound('bad'); down(true); },
    done() {
      const said = S.ai?.text || '';
      closeBubble();
      setBusy(false);
      if (S.replay) return;
      sound('done');
      if (S.spoken && said && S.settings.ses_oku) {
        setState('konus');
        Voice.speak(said, { onLevel: (v) => { hero && (hero.level = v); avatar && (avatar.level = v); }, onEnd: () => { setState('bekle'); if (S.live) startListening(); } });
      } else if (S.live) startListening();
      setTimeout(() => { if (!S.busy && $('#stateText').textContent === STATE_TEXT.bitti) setState('bekle'); }, 4000);
    },
  };

  function handle(e) { (handlers[e.type] || (() => {}))(e); }

  // ------------------------------------------------------------- bağlantı --
  let retry = 0;
  function connect() {
    const ws = new WebSocket(`ws://${location.host}/ws`);
    S.ws = ws;
    ws.onopen = () => { retry = 0; $('#footInfo').textContent = ''; };
    ws.onmessage = (m) => { try { handle(JSON.parse(m.data)); } catch (err) { console.error(err); } };
    ws.onclose = () => {
      $('#footInfo').textContent = 'Bağlantı koptu, yeniden bağlanıyor…';
      setTimeout(connect, Math.min(5000, 400 * 2 ** retry++));
    };
  }
  const send = (data) => { if (S.ws?.readyState === 1) S.ws.send(JSON.stringify(data)); else toast('Bağlantı yok; birazdan yeniden dene.'); };

  function setBusy(on) {
    S.busy = on;
    $('#sendBtn').classList.toggle('hidden', on);
    $('#stopBtn').classList.toggle('hidden', !on);
  }

  function submit(text, { spoken = false } = {}) {
    text = (text ?? $('#input').value).trim();
    if (!text && !S.images.length) return;
    if (S.busy) { toast('Görev sürüyor. Durdurmak için Esc.'); return; }
    S.spoken = spoken;
    Voice.hush();
    send({ type: 'task', chat: S.chat, text: text || 'Bu görüntüye bak ve ne gördüğünü söyle.', images: S.images, spoken });
    $('#input').value = '';
    autosize();
    S.images = [];
    renderAttachments();
    setBusy(true);
    sound('send');
  }

  // ------------------------------------------------------------- sohbetler --
  function renderChats() {
    const nav = $('#chats');
    nav.innerHTML = '';
    for (const c of S.chats) {
      const b = el('button', `chat-item${c.id === S.chat ? ' on' : ''}`, `<span>${esc(c.baslik || 'Görev')}</span><i title="Sil">${ICON('x', 13)}</i>`);
      b.onclick = (e) => { if (e.target.closest('i')) { e.stopPropagation(); removeChat(c.id); } else openChat(c.id); $('#side').classList.remove('open'); };
      nav.append(b);
    }
  }
  async function openChat(id) {
    if (S.busy) { toast('Görev sürerken sohbet değiştirilemez.'); return; }
    const data = await api(`/api/sohbet/${id}`);
    if (data.hata) return;
    S.chat = id;
    log.innerHTML = '';
    S.ai = null;
    S.tools = {};
    S.replay = true;
    for (const e of data.olaylar || []) { try { handle(e); } catch { /* eski olay */ } }
    closeBubble();
    S.replay = false;
    setBusy(false);
    setState('bekle');
    if ((data.olaylar || []).length) hideHero(); else $('#hero').classList.remove('gone');
    $('#chatTitle').textContent = data.baslik || 'SkyComet';
    renderChats();
    down(true);
  }
  async function newChat() {
    if (S.busy) { toast('Önce çalışan görevi bitir ya da durdur.'); return; }
    const chat = await api('/api/sohbetler', { method: 'POST' });
    S.chat = chat.id;
    log.innerHTML = '';
    S.ai = null;
    $('#hero').classList.remove('gone');
    $('#chatTitle').textContent = 'Yeni görev';
    setState('bekle');
    sound('open');
    $('#input').focus();
  }
  async function removeChat(id) {
    await api(`/api/sohbet/${id}`, { method: 'DELETE' });
    S.chats = S.chats.filter((c) => c.id !== id);
    if (id === S.chat) newChat();
    renderChats();
  }

  // ---------------------------------------------------------------- ayarlar --
  function applySettings() {
    const s = S.settings;
    const [icon, name] = MODES[s.mod] || MODES.normal;
    $('#modePill').innerHTML = `${ICON(icon, 15)}<span>${name}</span>`;
    document.body.classList.toggle('calm', s.animasyon === 'sakin');
    SFX_ENABLE(s.ses_efekt);
    refreshStatus();
  }
  async function saveSettings(change) {
    S.settings = await api('/api/ayarlar', { method: 'POST', body: change });
    applySettings();
  }
  async function refreshStatus() {
    try {
      const st = await api('/api/durum');
      S.status = st;
      const first = st.motorlar.find((m) => m.hazir && !m.dinlenme) || st.motorlar[0];
      const dot = $('#enginePill .dot');
      dot.className = `dot ${first?.hazir ? (first.dinlenme ? 'warn' : 'ok') : 'bad'}`;
      if (!S.busy) $('#enginePill span').textContent = S.settings.motor === 'otomatik' ? `${first?.ad || '—'}` : ENGINES[S.settings.motor];
      $('#remotePill span').textContent = st.uzaktan.acik ? 'Açık' : 'Kapalı';
      $('#remotePill').style.borderColor = st.uzaktan.acik ? 'rgba(77,255,176,.5)' : '';
    } catch { /* sunucu yeniden başlıyor */ }
  }
  setInterval(refreshStatus, 15000);

  // ---------------------------------------------------------------- paneller --
  const panel = $('#panel');
  const body = $('#panelBody');
  function openPanel(name) {
    sound('open');
    panel.classList.remove('hidden');
    PANELS[name]();
  }
  function closePanel() { panel.classList.add('hidden'); sound('close'); }
  $('#panelClose').onclick = closePanel;
  panel.onclick = (e) => { if (e.target === panel) closePanel(); };
  const seg = (items, current, onPick) => {
    const box = el('div', 'seg');
    for (const [key, [icon, name, sub]] of Object.entries(items)) {
      const b = el('button', key === current ? 'on' : '', `${ICON(icon, 16)}${esc(name)}<small>${esc(sub || '')}</small>`);
      b.onclick = () => { box.querySelectorAll('button').forEach((x) => x.classList.remove('on')); b.classList.add('on'); onPick(key); };
      box.append(b);
    }
    return box;
  };
  const switchRow = (label, on, onChange) => {
    const row = el('label', 'switch', `<span>${esc(label)}</span><input type="checkbox" ${on ? 'checked' : ''}>`);
    $('input', row).onchange = (e) => onChange(e.target.checked);
    return row;
  };

  const PANELS = {
    async ayarlar() {
      const s = S.settings;
      body.innerHTML = `<h2>${ICON('gear', 20)} Ayarlar</h2><p class="sub">SkyComet nasıl çalışsın?</p>`;
      const f1 = el('div', 'field', '<label>Çalışma modu</label>');
      f1.append(seg(MODES, s.mod, (k) => saveSettings({ mod: k })));
      const f2 = el('div', 'field', '<label>Yapay zekâ</label>');
      f2.append(seg({ otomatik: ['spark', 'Otomatik', 'takılırsa sıradaki'], 'gemini-web': ['globe', 'Gemini', 'tarayıcı hesabın'], 'github-models': ['github', 'GitHub Models', 'gh girişiyle'], 'gemini-api': ['key', 'Gemini API', 'anahtar varsa'] }, s.motor, (k) => saveSettings({ motor: k })));
      const f3 = el('div', 'field', `<label>Gemini hesabı</label><div class="row" style="display:flex;gap:8px;flex-wrap:wrap"><button class="b" id="gLogin">${ICON('unlock', 15)} Giriş penceresini aç</button><button class="b" id="gTest">${ICON('pulse', 15)} Bağlantıyı test et</button><span id="gRes" style="align-self:center;color:var(--mute)"></span></div>`);
      const f4 = el('div', 'field', `<label>GitHub Models modeli</label><select id="ghModel">${['openai/gpt-4.1', 'openai/gpt-4o', 'deepseek/DeepSeek-V3-0324', 'openai/gpt-4.1-mini', 'meta/Llama-4-Maverick-17B-128E-Instruct-FP8'].map((m) => `<option ${m === s.github_model ? 'selected' : ''}>${m}</option>`).join('')}</select>`);
      const f5 = el('div', 'field', `<label>Çalışma klasörü</label><input id="cwd" value="${esc(s.klasor)}">`);
      body.append(f1, f2, f3, f4, f5,
        switchRow('Gemini penceresi görünsün', s.gemini_pencere, (v) => saveSettings({ gemini_pencere: v })),
        switchRow('Sesli sorduğumda yanıtı sesli oku', s.ses_oku, (v) => saveSettings({ ses_oku: v })),
        switchRow('Ses efektleri', s.ses_efekt, (v) => saveSettings({ ses_efekt: v })),
        switchRow('Sakin animasyon (daha az hareket)', s.animasyon === 'sakin', (v) => saveSettings({ animasyon: v ? 'sakin' : 'tam' })));
      $('#gLogin').onclick = async () => { $('#gRes').textContent = 'açılıyor…'; const r = await api('/api/gemini/giris', { method: 'POST' }); $('#gRes').textContent = r.ok ? 'Chrome penceresinde giriş yap.' : r.hata; };
      $('#gTest').onclick = async () => { $('#gRes').textContent = 'deneniyor…'; const r = await api('/api/gemini/saglik'); $('#gRes').innerHTML = r.ok ? '<b style="color:var(--green)">Gemini hazır</b>' : `<b style="color:var(--red)">${esc(r.metin)}</b>`; };
      $('#ghModel').onchange = (e) => saveSettings({ github_model: e.target.value });
      $('#cwd').onchange = (e) => saveSettings({ klasor: e.target.value });
    },
    async hafiza() {
      const items = await api('/api/hafiza');
      body.innerHTML = `<h2>${ICON('brain', 20)} Hafıza</h2><p class="sub">SkyComet senin hakkında bunları hatırlar ve her görevde kullanır.</p><div class="field" style="display:flex;gap:8px"><input id="memIn" placeholder="Yeni not: örn. Raporları Excel olarak isterim"><button class="b go" id="memAdd">Ekle</button></div><div id="memList"></div>`;
      const draw = (list) => {
        $('#memList').innerHTML = list.length ? '' : '<p class="sub">Henüz not yok.</p>';
        list.forEach((m, i) => {
          const row = el('div', 'list-row', `<span>${esc(m.metin)}</span><small>${esc(m.zaman)}</small><button title="Sil">${ICON('x', 14)}</button>`);
          $('button', row).onclick = async () => draw(await api(`/api/hafiza?i=${i}`, { method: 'DELETE' }));
          $('#memList').append(row);
        });
      };
      draw(items);
      const add = async () => { const v = $('#memIn').value.trim(); if (v) { draw(await api('/api/hafiza', { method: 'POST', body: { metin: v } })); $('#memIn').value = ''; } };
      $('#memAdd').onclick = add;
      $('#memIn').onkeydown = (e) => { if (e.key === 'Enter') add(); };
    },
    async kasa() {
      const items = await api('/api/kasa');
      body.innerHTML = `<h2>${ICON('lock', 20)} Gizli kasa</h2><p class="sub">Parola, anahtar ve jetonlar Windows'un kendi şifrelemesiyle (DPAPI) saklanır. Yapay zekâya gitmez, çıktıda •••• görünür.</p>
        <div class="field" style="display:grid;grid-template-columns:1fr 1fr auto;gap:8px"><input id="vName" placeholder="ad (örn. gemini_api)"><input id="vVal" type="password" placeholder="değer"><button class="b go" id="vAdd">Kaydet</button></div>
        <p class="sub">İpucu: <code>gemini_api</code> adıyla ücretsiz Gemini API anahtarı eklersen en sağlam yedek motor açılır. <code>github_token</code> GitHub Models için özel jeton.</p><div id="vList"></div>`;
      const draw = (list) => {
        $('#vList').innerHTML = list.length ? '' : '<p class="sub">Kasa boş.</p>';
        for (const v of list) {
          const row = el('div', 'list-row', `<span>${ICON('key', 14)} ${esc(v.ad)} <small>${esc(v.aciklama || '')}</small></span><small>${esc(v.zaman)}</small><button title="Sil">${ICON('x', 14)}</button>`);
          $('button', row).onclick = async () => draw(await api(`/api/kasa?ad=${encodeURIComponent(v.ad)}`, { method: 'DELETE' }));
          $('#vList').append(row);
        }
      };
      draw(items);
      $('#vAdd').onclick = async () => {
        const ad = $('#vName').value.trim();
        const deger = $('#vVal').value;
        if (ad && deger) { draw(await api('/api/kasa', { method: 'POST', body: { ad, deger } })); $('#vName').value = ''; $('#vVal').value = ''; toast('Şifreli kasaya kondu'); }
      };
    },
    async uzaktan() {
      const st = await api('/api/uzaktan');
      body.innerHTML = `<h2>${ICON('satellite', 20)} Uzaktan bağlantı</h2><p class="sub">Telefondan ya da başka bir yerden GitHub üzerinden görev ver. Bilgisayarın internete açılmaz, bağlantı noktası açılmaz.</p>`;
      body.append(switchRow('Uzaktan bağlantı açık', st.acik, async (v) => { const r = await api('/api/uzaktan', { method: 'POST', body: { acik: v } }); toast(v ? 'Uzaktan bağlantı kuruluyor…' : 'Uzaktan bağlantı kapandı'); setTimeout(() => PANELS.uzaktan(), 2500); return r; }));
      const info = el('div', 'field');
      info.innerHTML = `${st.konu ? `<p>Görev konusu: <a href="${esc(st.konu)}" target="_blank" rel="noopener" style="color:var(--cyan)">${esc(st.depo)}</a></p>` : ''}${st.hata ? `<p class="error">${esc(st.hata)}</p>` : ''}
        <p class="sub"><b>Nasıl çalışır?</b> GitHub hesabında gizli <code>skycomet-uzaktan</code> deposu açılır. "SkyComet Görevler" konusuna yorum yazarsın ya da Actions sekmesinden <i>SkyComet görev</i> iş akışını çalıştırırsın; SkyComet yapar ve sonucu yorum olarak yazar.</p>
        <p class="sub"><b>Güvenlik:</b> yalnız senin yorumların görev sayılır · depo herkese açılırsa ya da biri eklenirse bağlantı kendini kapatır · uzaktan görevler hiçbir zaman Tam yetkide çalışmaz · riskli adım tek kullanımlık 6 haneli kodla onaylanır · dakikada en çok 4 görev · her şey denetim kaydına yazılır · <code>uzaktan kapat</code> yazınca bağlantı kesilir. GitHub'da iki adımlı doğrulamanı açık tut.</p>`;
      body.append(info);
    },
  };
  document.querySelectorAll('[data-panel]').forEach((b) => { b.onclick = () => openPanel(b.dataset.panel); });
  $('#modePill').onclick = () => { const keys = Object.keys(MODES); saveSettings({ mod: keys[(keys.indexOf(S.settings.mod) + 1) % keys.length] }); toast(`Mod: ${MODES[keys[(keys.indexOf(S.settings.mod) + 1) % keys.length]][1]}`); };
  $('#enginePill').onclick = () => openPanel('ayarlar');
  $('#remotePill').onclick = () => openPanel('uzaktan');

  // ------------------------------------------------------------ komut paleti --
  const COMMANDS = [
    ['plus', 'Yeni görev', 'Ctrl N', newChat],
    ['stop', 'Görevi durdur', 'Esc', () => send({ type: 'stop' })],
    ['mic', 'Sesli konuş', 'Ctrl Boşluk', () => toggleMic()],
    ['screen', 'Ekran görüntüsü ekle', '', () => screenshot()],
    ['shield', 'Modu değiştir', 'Ctrl M', () => $('#modePill').click()],
    ['gear', 'Ayarlar', '', () => openPanel('ayarlar')],
    ['brain', 'Hafıza', '', () => openPanel('hafiza')],
    ['lock', 'Gizli kasa', '', () => openPanel('kasa')],
    ['satellite', 'Uzaktan bağlantı', '', () => openPanel('uzaktan')],
    ['unlock', 'Gemini giriş penceresi', '', () => api('/api/gemini/giris', { method: 'POST' })],
    ['moon', 'Sakin animasyon aç/kapa', '', () => saveSettings({ animasyon: S.settings.animasyon === 'sakin' ? 'tam' : 'sakin' })],
    ['volume', 'Ses efektlerini aç/kapa', '', () => saveSettings({ ses_efekt: !S.settings.ses_efekt })],
  ];
  let palIndex = 0;
  function openPalette() {
    $('#palette').classList.remove('hidden');
    $('#palInput').value = '';
    drawPalette();
    $('#palInput').focus();
    sound('open');
  }
  function drawPalette() {
    const q = $('#palInput').value.toLocaleLowerCase('tr');
    const items = [...COMMANDS, ...S.chats.slice(0, 30).map((c) => ['message', c.baslik, 'sohbet', () => openChat(c.id)])].filter((c) => c[1].toLocaleLowerCase('tr').includes(q));
    palIndex = Math.min(palIndex, Math.max(0, items.length - 1));
    $('#palList').innerHTML = '';
    items.forEach((c, i) => {
      const row = el('div', `pal-item${i === palIndex ? ' on' : ''}`, `${ICON(c[0], 16)}<span>${esc(c[1])}</span><small>${esc(c[2])}</small>`);
      row.onclick = () => { $('#palette').classList.add('hidden'); c[3](); };
      $('#palList').append(row);
    });
    $('#palList').items = items;
  }
  $('#palInput').oninput = () => { palIndex = 0; drawPalette(); };
  $('#palInput').onkeydown = (e) => {
    const items = $('#palList').items || [];
    if (e.key === 'ArrowDown') { palIndex = Math.min(items.length - 1, palIndex + 1); drawPalette(); e.preventDefault(); }
    if (e.key === 'ArrowUp') { palIndex = Math.max(0, palIndex - 1); drawPalette(); e.preventDefault(); }
    if (e.key === 'Enter' && items[palIndex]) { $('#palette').classList.add('hidden'); items[palIndex][3](); }
    if (e.key === 'Escape') $('#palette').classList.add('hidden');
  };
  $('#palette').onclick = (e) => { if (e.target.id === 'palette') $('#palette').classList.add('hidden'); };
  $('#paletteBtn').onclick = openPalette;

  // ---------------------------------------------------------------- yazı alanı --
  const input = $('#input');
  function autosize() { input.style.height = 'auto'; input.style.height = `${Math.min(220, input.scrollHeight)}px`; }
  input.addEventListener('input', autosize);
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); }
  });
  input.addEventListener('paste', (e) => {
    for (const item of e.clipboardData?.items || []) {
      if (item.type.startsWith('image/')) { e.preventDefault(); readImage(item.getAsFile()); }
    }
  });
  $('#sendBtn').onclick = () => submit();
  $('#stopBtn').onclick = () => { send({ type: 'stop' }); Voice.hush(); };
  $('#attachBtn').onclick = () => $('#fileIn').click();
  $('#fileIn').onchange = (e) => { [...e.target.files].forEach(readImage); e.target.value = ''; };
  $('#shotBtn').onclick = () => screenshot();
  function readImage(file) {
    if (!file || S.images.length >= 6) return;
    const r = new FileReader();
    r.onload = () => { S.images.push(r.result); renderAttachments(); };
    r.readAsDataURL(file);
  }
  async function screenshot() {
    const r = await api('/api/ekran', { method: 'POST' });
    if (r.veri) { S.images.push(r.veri); renderAttachments(); toast('Ekran görüntüsü eklendi'); } else toast(r.hata || 'Alınamadı');
  }
  function renderAttachments() {
    const box = $('#attachments');
    box.innerHTML = '';
    S.images.forEach((src, i) => {
      const d = el('div', '', `<img src="${src}" alt=""><button>${ICON('x', 11)}</button>`);
      $('button', d).onclick = () => { S.images.splice(i, 1); renderAttachments(); };
      box.append(d);
    });
  }

  // --------------------------------------------------------------------- ses --
  function startListening() {
    if (!Voice.supported) { toast('Ses tanıma bu pencerede yok. Chrome ya da Edge kullan.'); return; }
    if (S.busy) return;
    $('#micBtn').classList.add('on');
    setState('dinle');
    sound('mic');
    Voice.listen({
      onInterim: (t) => { $('#interim').textContent = t; },
      onFinal: (t) => { $('#interim').textContent = ''; submit(t, { spoken: true }); },
      onEnd: (err) => { $('#micBtn').classList.remove('on'); $('#interim').textContent = ''; if (err) toast(err); if (!S.busy) setState('bekle'); },
    });
  }
  function toggleMic() { if (Voice.listening) Voice.stop(); else startListening(); }
  $('#micBtn').onclick = toggleMic;
  $('#liveToggle').onclick = () => {
    S.live = !S.live;
    $('#liveToggle').classList.toggle('on', S.live);
    toast(S.live ? 'Canlı konuşma açık: yanıttan sonra yeniden dinlerim.' : 'Canlı konuşma kapalı.');
    if (S.live && !S.busy) startListening();
  };

  // ------------------------------------------------------------------ kısayol --
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey && e.key.toLowerCase() === 'k') { e.preventDefault(); openPalette(); }
    else if (e.ctrlKey && e.key.toLowerCase() === 'n') { e.preventDefault(); newChat(); }
    else if (e.ctrlKey && e.key.toLowerCase() === 'm') { e.preventDefault(); $('#modePill').click(); }
    else if (e.ctrlKey && e.code === 'Space') { e.preventDefault(); toggleMic(); }
    else if (e.key === 'Escape') {
      if (!$('#palette').classList.contains('hidden')) $('#palette').classList.add('hidden');
      else if (!panel.classList.contains('hidden')) closePanel();
      else if (S.busy) { send({ type: 'stop' }); Voice.hush(); }
    }
  });
  $('#menuBtn').onclick = () => $('#side').classList.toggle('open');
  $('#newChat').onclick = newChat;

  // ------------------------------------------------------------------ başlat --
  function chips() {
    const box = $('#chips');
    CHIPS.forEach(([icon, title, ask], i) => {
      const b = el('button', 'chip', `${ICON(icon, 18)}<span>${esc(title)}</span>`);
      b.style.animationDelay = `${0.15 + i * 0.08}s`;
      b.onclick = () => submit(ask);
      box.append(b);
    });
  }

  const checks = [];
  async function preflight() {
    checks.push(['çekirdek', 'v' + (S.settings.version || '1')]);
    try {
      const st = await api('/api/durum');
      S.status = st;
      checks[0] = ['çekirdek', `${st.ad} ${st.surum}`];
      checks.push(['python oturumu', 'hazır'], ['powershell oturumu', 'hazır']);
      for (const m of st.motorlar) checks.push([m.ad.toLowerCase(), m.hazir ? (m.dinlenme ? 'dinleniyor' : 'hazır') : 'bağlı değil', !m.hazir]);
      checks.push(['güvenlik kalkanı', 'etkin'], ['uzaktan bağlantı', st.uzaktan.acik ? 'açık' : 'kapalı']);
    } catch { checks.push(['sunucu', 'bekleniyor', true]); }
  }

  window.addEventListener('load', () => {
    hero = new Comet($('#heroComet'), { scale: 1.4 });
    avatar = new Comet($('#avatar'), { scale: 0.32, sparks: false });
    chips();
    connect();
    preflight();
    const first = !sessionStorage.getItem('sky.booted');
    const reveal = () => {
      $('#app').classList.remove('hidden');
      requestAnimationFrame(() => { hero.fit(); avatar.fit(); });
      setState('bekle');
      input.focus();
      // Gemini'yi arka planda ısıt: ilk görev beklemesin
      api('/api/gemini/saglik').then((r) => {
        const dot = $('#enginePill .dot');
        if (!r.ok && r.tur === 'giris') { toast('Gemini girişi gerekli: Ayarlar → Giriş penceresini aç', 8000); dot.className = 'dot warn'; }
        else if (!r.ok) { toast(`Gemini: ${r.metin}. Yedek motor devrede.`, 7000); dot.className = 'dot warn'; }
      }).catch(() => {});
    };
    if (first) {
      sessionStorage.setItem('sky.booted', '1');
      BOOT(() => checks, reveal);
    } else {
      $('#boot').remove();
      reveal();
    }
  });
  addEventListener('resize', () => { hero?.fit(); avatar?.fit(); });
})();

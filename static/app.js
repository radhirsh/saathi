/* Saathi front end: speech in, translation streamed, speech out. No framework. */
(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];

  let LANGS = [];                       // from /api/languages
  const byCode = c => LANGS.find(l => l.code === c);
  const state = { traveller: 'ta', staff: 'te', ask: 'ta', busy: false };

  const EXAMPLES = [
    { lang: 'ta', text: 'ஹைதராபாத் போகும் ரயில் எந்த பிளாட்பாரம்? எனக்கு நேரம் ஆகிவிட்டது!' },
    { lang: 'te', text: 'వెయిటింగ్ రూమ్ ఎక్కడ ఉంది?' },
    { lang: 'hi', text: 'मेरा बैग खो गया है, पुलिस कहाँ है?' },
    { lang: 'ml', text: 'തിരുവനന്തപുരം ട്രെയിൻ ഏത് പ്ലാറ്റ്ഫോമിലാണ്?' },
    { lang: 'en', text: 'Is the Kaveri Coast Mail late?' },
  ];

  /* ---------------- helpers ---------------- */
  async function streamPost(url, body, onEvent) {
    const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    if (!r.ok) { onEvent({ t: 'error', message: `Request failed (${r.status})` }); return; }
    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
        if (line) onEvent(JSON.parse(line));
      }
    }
  }

  function speak(text, code) {
    if (!('speechSynthesis' in window) || !text) return false;
    const l = byCode(code); if (!l) return false;
    const voices = speechSynthesis.getVoices();
    const v = voices.find(v => v.lang === l.speech && /natural|online/i.test(v.name))
           || voices.find(v => v.lang === l.speech)
           || voices.find(v => v.lang.toLowerCase().startsWith(l.code + '-'));
    if (!v) return false;
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = v; u.lang = v.lang; u.rate = 0.95;
    speechSynthesis.speak(u);
    return true;
  }
  if ('speechSynthesis' in window) speechSynthesis.onvoiceschanged = () => speechSynthesis.getVoices();

  /* ---------------- speech recognition ---------------- */
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let rec = null, recSide = null;
  function listen(side) {
    if (!SR) return;
    if (rec) { rec.stop(); return; }
    const input = $(`.say[data-side="${side}"]`), mic = $(`.mic[data-side="${side}"]`);
    rec = new SR(); recSide = side;
    rec.lang = byCode(state[side]).speech; rec.interimResults = true; rec.continuous = false;
    let finalText = '';
    rec.onresult = e => {
      let interim = '';
      for (const res of e.results) (res.isFinal ? (finalText = res[0].transcript) : (interim += res[0].transcript));
      input.value = finalText || interim;
    };
    rec.onend = () => { mic.classList.remove('live'); rec = null; if (input.value.trim()) submit(side); };
    rec.onerror = e => { input.placeholder = e.error === 'not-allowed' ? 'Microphone blocked: allow it in the address bar' : 'Did not catch that, try again'; };
    mic.classList.add('live');
    rec.start();
  }

  /* ---------------- language chips ---------------- */
  function renderLangs() {
    $$('.langs').forEach(box => {
      const side = box.dataset.side;
      box.innerHTML = '';
      LANGS.forEach(l => {
        const b = document.createElement('button');
        b.className = 'lang' + (state[side] === l.code ? ' on' : '');
        b.textContent = l.native; b.title = l.name; b.lang = l.code;
        b.onclick = () => { state[side] = l.code; renderLangs(); updatePlaceholders(); };
        box.appendChild(b);
      });
    });
  }
  const HINT = { ta: 'பேசுங்கள் அல்லது தட்டச்சு செய்யுங்கள்…', te: 'మాట్లాడండి లేదా టైప్ చేయండి…', hi: 'बोलिए या लिखिए…',
                 kn: 'ಮಾತನಾಡಿ ಅಥವಾ ಟೈಪ್ ಮಾಡಿ…', ml: 'സംസാരിക്കുക അല്ലെങ്കിൽ ടൈപ്പ് ചെയ്യുക…', en: 'Speak or type…' };
  function updatePlaceholders() {
    ['traveller', 'staff'].forEach(s => $(`.say[data-side="${s}"]`).placeholder = HINT[state[s]] || 'Speak or type…');
    renderEmpty();
  }

  /* ---------------- bridge ---------------- */
  const feeds = { traveller: $('#feedTraveller'), staff: $('#feedStaff') };
  const other = s => (s === 'traveller' ? 'staff' : 'traveller');

  function renderEmpty() {
    for (const s of ['traveller', 'staff']) {
      if (feeds[s].querySelector('.msg')) continue;
      feeds[s].innerHTML = '';
      const p = document.createElement('p'); p.className = 'empty';
      p.textContent = s === 'traveller'
        ? `Traveller speaks ${byCode(state.traveller).name}. Staff will hear it in ${byCode(state.staff).name}.`
        : `You speak ${byCode(state.staff).name}. The traveller hears you in ${byCode(state.traveller).name}.`;
      feeds[s].appendChild(p);
    }
  }

  function bubble(side, cls, text, meta) {
    const feed = feeds[side];
    feed.querySelector('.empty')?.remove();
    const m = document.createElement('div'); m.className = 'msg ' + cls;
    const t = document.createElement('span'); t.className = 'txt'; t.textContent = text;
    m.appendChild(t);
    if (meta) { const mm = document.createElement('span'); mm.className = 'meta'; mm.textContent = meta; m.appendChild(mm); }
    feed.appendChild(m); feed.scrollTop = feed.scrollHeight;
    return m;
  }

  const trace = $('#trace');
  function traceReset() { $$('.step', trace).forEach(e => e.remove()); }
  function traceStep(name) {
    $$('.step.run', trace).forEach(e => { e.classList.remove('run'); e.classList.add('ok'); });
    const s = document.createElement('span'); s.className = 'step run'; s.textContent = name; trace.appendChild(s);
  }
  function traceDone(ms) {
    $$('.step.run', trace).forEach(e => { e.classList.remove('run'); e.classList.add('ok'); });
    if (ms) { const s = document.createElement('span'); s.className = 'step'; s.textContent = (ms / 1000).toFixed(1) + ' s'; trace.appendChild(s); }
  }

  async function bridgeSend(side, text) {
    const src = state[side], tgt = state[other(side)];
    bubble(side, 'mine', text);
    const pending = bubble(other(side), 'theirs pending', '');
    const txt = pending.querySelector('.txt');
    traceReset();
    await streamPost('/api/translate', { text, src, tgt, coach: side === 'traveller', staff_lang: state.staff }, ev => {
      if (ev.t === 'step') traceStep(ev.agent);
      else if (ev.t === 'delta') { txt.textContent += ev.text; feeds[other(side)].scrollTop = 1e9; }
      else if (ev.t === 'translation') {
        txt.textContent = ev.text; pending.classList.remove('pending');
        const meta = document.createElement('span'); meta.className = 'meta';
        meta.textContent = `${byCode(src).native} → ${byCode(tgt).native}`;
        pending.appendChild(meta);
        const play = document.createElement('button'); play.className = 'play'; play.textContent = '🔊'; play.title = 'Play again';
        play.onclick = () => speak(ev.text, tgt); pending.appendChild(play);
        if (!speak(ev.text, tgt)) meta.textContent += ' · no voice installed, showing text';
      }
      else if (ev.t === 'tone') showCoach(ev);
      else if (ev.t === 'error') { pending.classList.remove('pending'); pending.classList.add('err'); txt.textContent = ev.message; }
      else if (ev.t === 'done') traceDone(ev.ms);
    });
  }

  function showCoach(ev) {
    const c = $('#coach'); c.hidden = false;
    const m = $('#mood'); m.className = 'mood ' + ev.mood; m.textContent = ev.mood;
    $('#tip').textContent = ev.tip;
  }

  $('#flipBtn').onclick = e => {
    $('#sideTraveller').classList.toggle('flipped');
    e.currentTarget.classList.toggle('on');
  };

  /* ---------------- ask ---------------- */
  const steps = $('#askSteps');
  function stepAdd(name) {
    $$('li.run', steps).forEach(li => { li.classList.remove('run'); li.classList.add('ok'); });
    const li = document.createElement('li'); li.className = 'run';
    const a = document.createElement('span'); a.textContent = name; li.appendChild(a);
    steps.appendChild(li);
  }

  function renderFacts(facts) {
    const box = $('#askFacts'); box.innerHTML = ''; box.classList.toggle('muted', !facts.length);
    if (!facts.length) { box.textContent = 'Nothing matched: handing over to staff.'; return; }
    for (const f of facts) {
      const d = document.createElement('div'); d.className = 'fact';
      const b = document.createElement('b');
      if (f.type === 'train') {
        b.textContent = `${f.number} ${f.name}`;
        d.append(b, document.createElement('br'), `→ ${f.to} · ${f.departs} · Platform ${f.platform} · ${f.status}`);
      } else { b.textContent = f.name; d.append(b, document.createElement('br'), f.where); }
      box.appendChild(d);
    }
  }

  let lastAnswer = '';
  async function askSend(text) {
    const lang = state.ask;
    $('#reply').hidden = false;
    const out = $('#replyText'); out.textContent = ''; out.classList.add('pending');
    const badge = $('#badge'); badge.className = 'badge'; badge.textContent = '';
    $('#askEnglish').textContent = '…'; $('#askFacts').textContent = '…'; $('#askTone').textContent = '…';
    steps.innerHTML = '';
    const t0 = performance.now();
    await streamPost('/api/ask', { text, lang, staff_lang: 'en' }, ev => {
      if (ev.t === 'step') stepAdd(ev.agent);
      else if (ev.t === 'english') { $('#askEnglish').textContent = ev.text; $('#askEnglish').classList.remove('muted'); }
      else if (ev.t === 'facts') renderFacts(ev.facts);
      else if (ev.t === 'delta') out.textContent += ev.text;
      else if (ev.t === 'verify') {
        const li = document.createElement('li'); li.className = ev.ok ? 'ok' : 'run';
        li.textContent = ev.ok ? 'Every number matches station data' : `Unsupported: ${ev.unsupported.join(', ')}; rewriting from facts`;
        steps.appendChild(li);
      }
      else if (ev.t === 'final') {
        out.classList.remove('pending'); out.textContent = ev.answer; lastAnswer = ev.answer;
        if (ev.handover) { badge.classList.add('hand'); badge.textContent = '⚑ Handed to staff'; }
        else { badge.classList.add('ok'); badge.textContent = '✓ Checked against station data'; }
        speak(ev.answer, lang);
      }
      else if (ev.t === 'tone') {
        const box = $('#askTone'); box.innerHTML = ''; box.classList.remove('muted');
        const m = document.createElement('span'); m.className = 'mood ' + ev.mood; m.textContent = ev.mood;
        const tip = document.createElement('p'); tip.style.marginTop = '6px'; tip.style.fontSize = '14px'; tip.textContent = ev.tip;
        box.append(m, tip);
      }
      else if (ev.t === 'error') { out.classList.remove('pending'); out.textContent = ev.message; }
      else if (ev.t === 'done') {
        $$('li.run', steps).forEach(li => { li.classList.remove('run'); li.classList.add('ok'); });
        const li = document.createElement('li'); li.className = 'muted';
        li.textContent = `Total ${((performance.now() - t0) / 1000).toFixed(1)} s`; steps.appendChild(li);
      }
    });
  }
  $('#replayAsk').onclick = () => speak(lastAnswer, state.ask);

  function renderExamples() {
    const box = $('#examples'); box.innerHTML = '';
    for (const ex of EXAMPLES) {
      const b = document.createElement('button'); b.className = 'ex'; b.textContent = ex.text; b.lang = ex.lang;
      b.onclick = () => { state.ask = ex.lang; renderLangs(); $('.say[data-side="ask"]').value = ex.text; submit('ask'); };
      box.appendChild(b);
    }
  }

  /* ---------------- wiring ---------------- */
  async function submit(side) {
    const input = $(`.say[data-side="${side}"]`);
    const text = input.value.trim();
    if (!text || state.busy) return;
    state.busy = true; input.value = '';
    $$('.send,.mic').forEach(b => b.disabled = true);
    try { side === 'ask' ? await askSend(text) : await bridgeSend(side, text); }
    finally { state.busy = false; $$('.send').forEach(b => b.disabled = false); $$('.mic').forEach(b => b.disabled = !SR); }
  }

  $$('.send').forEach(b => b.onclick = () => submit(b.dataset.side));
  $$('.say').forEach(i => i.addEventListener('keydown', e => { if (e.key === 'Enter') submit(i.dataset.side); }));
  $$('.mic').forEach(b => { b.disabled = !SR; if (!SR) b.title = 'Speech input needs Chrome or Edge'; b.onclick = () => listen(b.dataset.side); });

  $$('.mode').forEach(b => b.onclick = () => {
    $$('.mode').forEach(x => x.classList.toggle('on', x === b));
    $$('.view').forEach(v => v.classList.toggle('on', v.id === b.dataset.mode));
  });

  (async () => {
    LANGS = await (await fetch('/api/languages')).json();
    renderLangs(); updatePlaceholders(); renderExamples();
    const st = $('#status');
    try {
      const h = await (await fetch('/api/health')).json();
      st.classList.add(h.llm_reachable ? 'ok' : 'bad');
      $('#statusText').textContent = h.llm_reachable ? `${h.model} · runs locally` : `model offline (${h.model})`;
    } catch { st.classList.add('bad'); $('#statusText').textContent = 'server offline'; }
  })();
})();

/* Saathi kiosk: press, speak in any language, hear the answer. No reading needed. */
(() => {
  const $ = s => document.querySelector(s);
  const body = document.body;
  const setState = s => { body.dataset.state = s; };

  let LANGS = [];
  const byCode = c => LANGS.find(l => l.code === c);

  const GREETINGS = [
    ['ta', 'வணக்கம்! என்ன உதவி வேண்டும்?'],
    ['te', 'నమస్కారం! మీకు ఏ సహాయం కావాలి?'],
    ['hi', 'नमस्ते! बताइए, क्या मदद करूँ?'],
    ['kn', 'ನಮಸ್ಕಾರ! ಏನು ಸಹಾಯ ಬೇಕು?'],
    ['ml', 'നമസ്കാരം! എന്ത് സഹായം വേണം?'],
    ['bn', 'নমস্কার! কী সাহায্য চাই?'],
    ['en', 'Welcome! How can I help?'],
  ];
  // said the moment the language is recognised, so the traveller hears a reply at once
  const HOLD = {
    ta: 'ஒரு நிமிடம், பார்க்கிறேன்.', te: 'ఒక్క నిమిషం, చూస్తాను.', hi: 'एक पल, मैं देखती हूँ।',
    kn: 'ಒಂದು ನಿಮಿಷ, ನೋಡುತ್ತೇನೆ.', ml: 'ഒരു നിമിഷം, നോക്കട്ടെ.', mr: 'एक क्षण, मी पाहते.',
    bn: 'এক মুহূর্ত, দেখছি।', gu: 'એક ક્ષણ, હું જોઉં છું.', pa: 'ਇੱਕ ਪਲ, ਮੈਂ ਵੇਖਦੀ ਹਾਂ।',
    ur: 'ایک لمحہ، میں دیکھتی ہوں۔', en: 'One moment, let me check.',
  };
  const SORRY = {
    ta: 'மன்னிக்கவும், மீண்டும் சொல்லுங்கள்.', te: 'క్షమించండి, మళ్ళీ చెప్పండి.', hi: 'माफ़ कीजिए, फिर से बोलिए।',
    kn: 'ಕ್ಷಮಿಸಿ, ಮತ್ತೊಮ್ಮೆ ಹೇಳಿ.', ml: 'ക്ഷമിക്കണം, ഒന്നുകൂടി പറയാമോ?', mr: 'माफ करा, पुन्हा सांगा.',
    bn: 'দুঃখিত, আবার বলুন।', gu: 'માફ કરશો, ફરી બોલો.', pa: 'ਮਾਫ਼ ਕਰਨਾ, ਫਿਰ ਬੋਲੋ।',
    ur: 'معاف کیجیے، دوبارہ بولیے۔', en: 'Sorry, please say that again.',
  };
  const ICONS = {
    'Waiting room': '🪑', 'Toilets': '🚻', 'Drinking water': '🚰', 'Food court': '🍽️', 'Ticket counter': '🎫',
    'Enquiry counter': 'ℹ️', 'Cloak room': '🧳', 'Lift and ramp': '🛗', 'Wheelchair': '♿',
    'Railway police (RPF)': '👮', 'ATM': '🏧', 'Medical help': '⛑️', 'Taxi and auto stand': '🛺',
  };

  /* ---------------- lady image (falls back to a placeholder until you add one) ---------------- */
  const lady = $('#lady');
  const noLady = () => { lady.style.display = 'none'; $('#ladyFallback').classList.add('on'); };
  lady.onerror = noLady;
  if (lady.complete && !lady.naturalWidth) noLady();  // already failed before this script ran

  /* ---------------- idle greeting carousel ---------------- */
  let gi = 0;
  setInterval(() => {
    if (body.dataset.state !== 'idle') return;
    const g = $('#greet'); g.classList.add('fade');
    setTimeout(() => { gi = (gi + 1) % GREETINGS.length; g.textContent = GREETINGS[gi][1]; g.lang = GREETINGS[gi][0]; g.classList.remove('fade'); }, 500);
  }, 3200);

  /* ---------------- voice out: a female natural voice in the traveller's language ---------------- */
  const FEMALE = /pallavi|shruti|swara|sapna|sobhana|aarohi|tanishaa|dhwani|ojas|neerja|gul|vaani|female|heera|kalpana/i;
  function pickVoice(code) {
    const l = byCode(code); if (!l || !('speechSynthesis' in window)) return null;
    const vs = speechSynthesis.getVoices().filter(v => v.lang === l.speech || v.lang.toLowerCase().startsWith(code + '-'));
    return vs.find(v => /natural|online/i.test(v.name) && FEMALE.test(v.name))
        || vs.find(v => /natural|online/i.test(v.name)) || vs.find(v => FEMALE.test(v.name)) || vs[0] || null;
  }
  // 1st choice: the server voices the reply (same female voice everywhere); 2nd: the browser's own voice
  const player = new Audio();
  let sayId = 0;
  const sound = blob => window.__onSound && window.__onSound(blob);  // hook for the demo recorder
  async function say(text, code, { after } = {}) {
    const id = ++sayId;
    player.pause(); speechSynthesis && speechSynthesis.cancel();
    if (!text) { after && after(); return false; }
    try {
      const r = await fetch('/api/speak', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, lang: code }) });
      if (!r.ok) throw new Error(r.status);
      const blob = await r.blob(), url = URL.createObjectURL(blob);
      if (id !== sayId) return true;                     // something newer is already being said
      player.src = url;
      player.addEventListener('playing', () => sound(blob), { once: true });
      player.onplay = () => { if (body.dataset.state === 'answer') setState('speaking'); };
      player.onended = player.onerror = () => { URL.revokeObjectURL(url); if (body.dataset.state === 'speaking') setState('answer'); after && after(); };
      await player.play();
      return true;
    } catch { return browserSay(text, code, after); }
  }
  function browserSay(text, code, after) {
    const v = pickVoice(code);
    if (!v || !text) { after && after(); return false; }
    speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.voice = v; u.lang = v.lang; u.rate = 0.95;
    u.onstart = () => { if (body.dataset.state === 'answer') setState('speaking'); };
    u.onend = u.onerror = () => { if (body.dataset.state === 'speaking') setState('answer'); after && after(); };
    speechSynthesis.speak(u);
    return true;
  }
  if ('speechSynthesis' in window) speechSynthesis.onvoiceschanged = () => speechSynthesis.getVoices();

  /* ---------------- steps ---------------- */
  function step(name) {
    let passed = true;
    document.querySelectorAll('#steps li').forEach(li => {
      if (li.dataset.step === name) { li.className = 'active'; passed = false; }
      else li.className = passed ? 'done' : '';
    });
  }
  const resetSteps = () => document.querySelectorAll('#steps li').forEach(li => (li.className = ''));

  /* ---------------- voice in: record until the traveller stops talking ---------------- */
  let rec = null, stream = null, audioCtx = null, idleTimer = null;
  async function startListening() {
    clearTimeout(idleTimer);
    player.pause(); speechSynthesis && speechSynthesis.cancel();
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      $('#talkLabel').innerHTML = 'Microphone blocked<br><span>Allow the microphone in the address bar</span>';
      return;
    }
    resetSteps(); step('hear');
    $('#heardLang').classList.remove('on');
    $('#workTitle').textContent = 'Listening… speak now';
    setState('listening');

    const chunks = [];
    rec = new MediaRecorder(stream, MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? { mimeType: 'audio/webm;codecs=opus' } : {});
    rec.ondataavailable = e => e.data.size && chunks.push(e.data);
    rec.onstop = () => { stream.getTracks().forEach(t => t.stop()); audioCtx && audioCtx.close(); handleAudio(new Blob(chunks, { type: rec.mimeType }), heardSpeech); };
    rec.start(250);

    // simple voice-activity detection: stop 1.3 s after the traveller goes quiet
    audioCtx = new AudioContext();
    const an = audioCtx.createAnalyser(); an.fftSize = 2048;
    audioCtx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(an.fftSize);
    const t0 = performance.now();
    let floor = 0.01, n = 0, voiced = 0, lastVoice = 0, heardSpeech = false;
    const tick = () => {
      if (!rec || rec.state !== 'recording') return;
      an.getFloatTimeDomainData(buf);
      const rms = Math.sqrt(buf.reduce((s, x) => s + x * x, 0) / buf.length);
      const now = performance.now() - t0;
      if (now < 350) { floor = (floor * n + rms) / ++n; }
      const thr = Math.max(0.015, floor * 2.5);
      $('#meterBar').style.width = Math.min(100, rms / thr * 40) + '%';
      if (rms > thr) { voiced += 16; lastVoice = now; if (voiced > 150) heardSpeech = true; }
      if ((heardSpeech && now - lastVoice > 1300) || now > 12000 || (!heardSpeech && now > 7000)) { stopListening(); return; }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
  function stopListening() { if (rec && rec.state === 'recording') rec.stop(); rec = null; }

  async function handleAudio(blob, heardSpeech) {
    if (!heardSpeech || blob.size < 2000) return sorry();
    setState('hearing');
    $('#workTitle').textContent = 'Understanding your voice…';
    let heard;
    try {
      const r = await fetch('/api/listen', { method: 'POST', body: blob, headers: { 'Content-Type': blob.type || 'audio/webm' } });
      heard = await r.json();
      if (!r.ok) throw new Error(heard.detail || r.status);
    } catch { return sorry(); }
    if (!heard.text) return sorry(heard.lang);

    const lang = heard.lang;
    $('#heardLang').textContent = '🗣 ' + (heard.native || lang);
    $('#heardLang').classList.add('on');
    $('#heard').textContent = `Heard: ${heard.native}`;
    $('#workTitle').textContent = HOLD[lang] || HOLD.en;
    setState('thinking');
    say(HOLD[lang] || HOLD.en, lang);
    ask(heard.text, lang);
  }

  function sorry(lang) {
    setState('idle');
    const msg = lang && SORRY[lang] ? SORRY[lang] : SORRY.en;
    $('#greet').textContent = msg; $('#greetSub').textContent = 'Press the button and speak again';
    say(msg, lang || 'en');
    setTimeout(() => { $('#greetSub').textContent = 'Welcome! How can I help?'; }, 6000);
  }

  /* ---------------- ask the station agents ---------------- */
  async function ask(text, lang) {
    let facts = [], final = null;
    const r = await fetch('/api/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text, lang, staff_lang: 'en', spoken: true }) });
    const rd = r.body.getReader(), dec = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await rd.read();
      if (done) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf('\n')) >= 0) {
        const line = buf.slice(0, i).trim(); buf = buf.slice(i + 1);
        if (!line) continue;
        const ev = JSON.parse(line);
        if (ev.t === 'step' && ev.step !== 'tone') step(ev.step);
        if (ev.t === 'english') $('#heard').textContent += `  ·  understood as: “${ev.text}”`;
        if (ev.t === 'facts') facts = ev.facts;
        if (ev.t === 'final') { final = ev; showAnswer(ev, facts, lang); }
        if (ev.t === 'error' && !final) sorry(lang);
      }
    }
  }

  function showAnswer(ev, facts, lang) {
    // safety first: if police or medical help matched, that is the sign to show
    const f = facts.find(x => ['Railway police (RPF)', 'Medical help'].includes(x.name)) || facts[0];
    let icon = '🙋', pf = null;
    if (ev.handover || !f) icon = '🙋';
    else if (f.type === 'train') { icon = '🚆'; pf = f.platform; }
    else { icon = ICONS[f.name] || 'ℹ️'; const m = /platform (\d+)/i.exec(f.where); pf = m ? m[1] : null; }
    $('#bigIcon').textContent = icon;
    $('#bigSign').classList.toggle('hidden', pf == null);
    if (pf != null) $('#bigSign b').textContent = pf;
    $('#answerText').textContent = ev.answer;
    $('#answerText').lang = lang;
    const ok = $('#okBadge');
    ok.textContent = ev.handover ? '🙋 A staff member will help you' : '✓ Checked against station data';
    ok.classList.toggle('warn', !!ev.handover);
    setState('answer');
    const back = () => { clearTimeout(idleTimer); idleTimer = setTimeout(goIdle, 30000); };
    say(ev.answer, lang, { after: back }).then(ok => ok || back());
    $('#replay').onclick = () => say(ev.answer, lang, { after: back });
  }

  function goIdle() {
    setState('idle'); resetSteps();
    $('#heard').textContent = '';
    $('#greetSub').textContent = 'Welcome! How can I help?';
  }

  /* ---------------- wiring ---------------- */
  $('#mic').onclick = () => {
    if (body.dataset.state === 'listening') return stopListening();
    if (['hearing', 'thinking'].includes(body.dataset.state)) return;
    startListening();
  };

  fetch('/api/languages').then(r => r.json()).then(ls => {
    LANGS = ls;
    $('#langs').innerHTML = ls.map(l => `<span lang="${l.code}">${l.native}</span>`).join('');
  });

  // for demos and tests: feed a recorded clip instead of the microphone
  window.saathiKiosk = {
    handleAudio: blob => { resetSteps(); step('hear'); setState('hearing'); handleAudio(blob, true); },
    // plays a recorded traveller clip as if spoken into the mic: listening glow + live level meter
    async demoSpeak(blob) {
      clearTimeout(idleTimer); player.pause();
      resetSteps(); step('hear'); $('#heardLang').classList.remove('on');
      $('#workTitle').textContent = 'Listening… speak now';
      setState('listening');
      const ctx = new AudioContext(), src = ctx.createBufferSource(), an = ctx.createAnalyser();
      src.buffer = await ctx.decodeAudioData(await blob.arrayBuffer());
      src.connect(an); an.connect(ctx.destination);
      const buf = new Float32Array(an.fftSize);
      const meter = () => {
        if (body.dataset.state !== 'listening') return;
        an.getFloatTimeDomainData(buf);
        const rms = Math.sqrt(buf.reduce((s, x) => s + x * x, 0) / buf.length);
        $('#meterBar').style.width = Math.min(100, rms * 900) + '%';
        requestAnimationFrame(meter);
      };
      src.onended = () => { ctx.close(); setTimeout(() => handleAudio(blob, true), 700); };
      src.start(); sound(blob); requestAnimationFrame(meter);
    },
    say, pickVoice,
  };
})();

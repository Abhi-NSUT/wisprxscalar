// Parchi kiosk: voice-only OPD registration.
// Flow: pick language (or just speak) -> app speaks a question -> mic listens until ~1.5 s of
// silence -> audio goes to /api/turn -> form fills live -> next question ... -> token / emergency.
(() => {
  const $ = (id) => document.getElementById(id);

  const UI = {
    hi: {
      listening: "बोलिए… मैं सुन रहा हूँ", go_on: "बोलते रहिए… मैं सुन रहा हूँ", thinking: "सुन रहा हूँ… समझ रहा हूँ", speaking: "",
      tap: "बोलने के लिए माइक दबाइए", model: "मॉडल तैयार हो रहा है… पहली बार में एक मिनट लग सकता है",
      mic_denied: "माइक की अनुमति दीजिए", error: "कुछ गड़बड़ हुई। माइक दबाकर फिर बोलिए।",
      replay: "फिर से सुनिए", restart: "नया मरीज़", form: "ओपीडी रजिस्ट्रेशन", your_token: "आपका टोकन",
      print: "पर्ची प्रिंट कीजिए", em_title: "तुरंत इमरजेंसी वार्ड जाइए",
      fields: { name: "नाम", age: "उम्र", gender: "लिंग", complaint: "तकलीफ", duration_days: "कितने दिन से",
                phone: "मोबाइल", location: "गांव / शहर" },
      M: "पुरुष", F: "महिला", days: (n) => (n === 0 ? "आज से" : n === 1 ? "कल से" : `${n} दिन`),
    },
    en: {
      listening: "Speak now… I am listening", go_on: "Go on… I am still listening", thinking: "Listening… understanding", speaking: "",
      tap: "Tap the mic to speak", model: "Speech model is loading… the first time can take a minute",
      mic_denied: "Please allow microphone access", error: "Something went wrong. Tap the mic and speak again.",
      replay: "Hear again", restart: "New patient", form: "OPD Registration", your_token: "Your token",
      print: "Print parchi", em_title: "Go to the Emergency ward now",
      fields: { name: "Name", age: "Age", gender: "Gender", complaint: "Problem", duration_days: "Since",
                phone: "Mobile", location: "Village / city" },
      M: "Male", F: "Female", days: (n) => (n === 0 ? "today" : n === 1 ? "1 day" : `${n} days`),
    },
    mr: {
      listening: "बोला… मी ऐकतोय", go_on: "बोलत राहा… मी ऐकतोय", thinking: "ऐकतोय… समजून घेतोय", speaking: "",
      tap: "बोलण्यासाठी माइक दाबा", model: "मॉडेल तयार होत आहे… पहिल्यांदा एक मिनिट लागू शकतो",
      mic_denied: "माइकची परवानगी द्या", error: "काहीतरी चुकलं. माइक दाबून पुन्हा बोला.",
      replay: "पुन्हा ऐका", restart: "नवीन रुग्ण", form: "ओपीडी नोंदणी", your_token: "तुमचा टोकन",
      print: "पावती प्रिंट करा", em_title: "लगेच इमर्जन्सी वॉर्डमध्ये जा",
      fields: { name: "नाव", age: "वय", gender: "लिंग", complaint: "त्रास", duration_days: "किती दिवस",
                phone: "मोबाईल", location: "गाव / शहर" },
      M: "पुरुष", F: "स्त्री", days: (n) => (n === 0 ? "आजपासून" : n === 1 ? "कालपासून" : `${n} दिवस`),
    },
  };
  const FIELD_ORDER = ["name", "age", "gender", "complaint", "duration_days", "phone", "location"];
  const VOICE_LANG = { hi: ["hi-IN", "hi"], en: ["en-IN", "en-GB", "en-US", "en"], mr: ["mr-IN", "mr", "hi-IN", "hi"] };

  // Listening is tuned so a patient who pauses to think is not cut off:
  //  - end-of-answer silence depends on the question (yes/no ends sooner; phone numbers, the
  //    first open answer and the complaint wait longer) and grows if they have barely started;
  //  - no short hard limit: 60 s is only a safety net, and whatever was heard is still sent;
  //  - if the server says the sentence sounds unfinished ("…और", "मेरा नाम"), it keeps listening.
  const MIN_SPEECH_MS = 250, NO_SPEECH_MS = 10000, MAX_UTTERANCE_MS = 60000;
  const SILENCE_BY_SLOT = {
    confirm: 1500, gender: 1500, age: 1800, duration_days: 1800,
    name: 2200, location: 2200, complaint: 2500, phone: 2800, first: 2800,
  };
  function silenceLimit(speechMs) {
    const r = st.resp || {};
    const key = !r.slots || !Object.keys(r.slots).length ? "first"
      : r.state === "CONFIRMING" ? "confirm" : (r.expected || "name");
    let ms = SILENCE_BY_SLOT[key] || 2000;
    if (speechMs < 1200) ms += 1000;  // "मेरा नाम…" then a pause: probably thinking, not done
    return ms;
  }

  const st = {
    session: null, lang: "hi", stream: null, ctx: null, analyser: null, recorder: null,
    listening: false, busy: false, speaking: false, prompt: "", misses: 0, timers: [], resp: null,
    demo: null,  // queue of recorded clip URLs while a demo scenario plays
    speakId: 0,  // bumped on every new speak / interruption
  };
  const L = () => UI[st.lang] || UI.hi;

  // ---------- screens ----------
  function show(id) {
    for (const s of ["screen-start", "screen-convo", "screen-done", "screen-emergency"]) $(s).hidden = s !== id;
  }
  function setStatus(text) { $("status").textContent = text || ""; }
  function micClass(cls) {
    $("mic").className = "mic-btn" + (cls ? " " + cls : "");
  }
  // 🔊 picker: lists voices for the current language so staff can choose one that really speaks
  // Hindi on this machine; the choice is remembered per language.
  const TEST_PHRASE = { hi: "नमस्ते आपका नाम क्या है", en: "Namaste what is your name", mr: "नमस्कार तुमचं नाव काय आहे" };
  async function fillVoicePicker() {
    await voicesReady;
    const sel = $("voice-select");
    const lang = st.lang || "hi";
    const codes = (VOICE_LANG[lang] || VOICE_LANG.hi).map((c) => c.toLowerCase().split("-")[0]);
    const voices = speechSynthesis.getVoices().filter((v) => codes.includes(v.lang.replace("_", "-").toLowerCase().split("-")[0]));
    const current = pickVoice(lang);
    sel.innerHTML = "";
    for (const v of voices) {
      const o = document.createElement("option");
      o.value = v.name;
      o.textContent = `${v.name} (${v.lang})`;
      if (current && v.name === current.name) o.selected = true;
      sel.append(o);
    }
    if (!voices.length) sel.innerHTML = "<option>no voice for this language</option>";
  }
  function setupVoicePicker() {
    if (!window.speechSynthesis) { $("voice-select").closest("label").hidden = true; return; }
    $("voice-select").addEventListener("change", (e) => {
      const lang = st.lang || "hi";
      localStorage.setItem(`parchi.voice.${lang}`, e.target.value);
      delete voiceCache[lang];
      speak(TEST_PHRASE[lang]);
    });
    $("voice-test").addEventListener("click", () => speak(TEST_PHRASE[st.lang || "hi"]));
    fillVoicePicker();
  }

  function applyI18n() {
    if (window.speechSynthesis) fillVoicePicker();
    document.documentElement.lang = st.lang;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const v = L()[el.dataset.i18n];
      if (typeof v === "string") el.textContent = v;
    });
  }

  // ---------- health / badges ----------
  async function pollHealth() {
    try {
      const h = await (await fetch("/api/health")).json();
      $("hospital").textContent = h.hospital;
      const mode = $("mode-badge");
      mode.hidden = false;
      mode.textContent = h.llm_enabled ? "LLM on" : "LLM key not set — using offline mode";
      mode.classList.toggle("ok", h.llm_enabled);
      const model = $("model-badge");
      if (h.stt_status === "ready") {
        model.hidden = true;
        return;
      }
      model.hidden = false;
      model.className = "badge " + (h.stt_status === "error" ? "" : "info");
      model.textContent = h.stt_status === "error" ? "Speech model failed to load" : "Speech model loading…";
      if (h.stt_status !== "error") setTimeout(pollHealth, 3000);
    } catch {
      $("mode-badge").hidden = false;
      $("mode-badge").textContent = "Server not reachable";
      setTimeout(pollHealth, 5000);
    }
  }

  // ---------- speech out ----------
  // Chrome loads its voice list asynchronously (slowly when many voices are installed). Speaking
  // before it is ready makes Chrome use the default voice, e.g. an English one that cannot read
  // Devanagari and only says the "?". So every speak() waits for the list first.
  const voicesReady = new Promise((resolve) => {
    if (!window.speechSynthesis) return resolve();
    const check = () => speechSynthesis.getVoices().length > 0 && resolve();
    check();
    speechSynthesis.addEventListener("voiceschanged", check);
    setTimeout(resolve, 3000);
  });
  // Voices known to read these languages well, best first.
  const PREFERRED = {
    // Google voices first: in Chrome on macOS, Lekha is listed but can silently fall back to the
    // default (often English) voice, which reads only the digits of Hindi text.
    hi: ["Google हिन्दी", "Lekha"], en: ["Google UK English Female", "Rishi", "Veena"], mr: ["Google मराठी"],
  };
  const voiceCache = {};

  function pickVoice(lang) {
    if (voiceCache[lang]) return voiceCache[lang];
    const voices = window.speechSynthesis ? speechSynthesis.getVoices() : [];
    const saved = localStorage.getItem(`parchi.voice.${lang}`);  // chosen in the 🔊 picker
    const savedVoice = saved && voices.find((x) => x.name === saved);
    if (savedVoice) return (voiceCache[lang] = savedVoice);
    const norm = (x) => x.lang.replace("_", "-").toLowerCase();
    for (const want of VOICE_LANG[lang] || VOICE_LANG.hi) {
      const w = want.toLowerCase();
      const matches = voices.filter((x) => norm(x) === w || norm(x).startsWith(w + "-") || norm(x) === w.split("-")[0]);
      if (!matches.length) continue;
      const prefs = [...(PREFERRED[lang] || []), ...PREFERRED.hi];
      const rank = (x) => {
        // exact built-in names first; voices added by extensions ("Chrome OS …", "… (Natural)")
        // are listed by Chrome but often can't speak from a web page, so they go last
        const exact = prefs.indexOf(x.name);
        const prefix = prefs.findIndex((n) => x.name.startsWith(n));
        const base = exact !== -1 ? exact : prefix !== -1 ? 20 + prefix : 50;
        return base + (/^Chrome OS|\(Natural\)/.test(x.name) ? 100 : 0);
      };
      matches.sort((a, b) => rank(a) - rank(b));
      voiceCache[lang] = matches[0];
      console.info("[Parchi] voice for", lang, "=", matches[0].name, matches[0].lang);
      return matches[0];
    }
    return null;
  }

  // What the voice should hear: whole sentences with NO punctuation. macOS Indian voices (Lekha)
  // read punctuation aloud in English ("question mark", "comma"), and Chrome on macOS clips very
  // short utterances (one-word phrases vanished, leaving only the phone digits audible). So:
  // split only at sentence ends, turn other punctuation into spaces, and merge fragments shorter
  // than 3 words into a neighbour. The screen keeps the original text.
  function speechPhrases(text) {
    const sentences = text
      .replace(/['"‘’“”«»]/g, "")
      .split(/[।॥.?？!！]+/)
      .map((p) => p.replace(/[^\p{L}\p{M}\p{N}\s]/gu, " ").replace(/\s+/g, " ").trim())
      .filter(Boolean);
    const out = [];
    for (const sentence of sentences) {
      const last = out[out.length - 1];
      if (last && (sentence.split(" ").length < 3 || last.split(" ").length < 3)) out[out.length - 1] = `${last} ${sentence}`;
      else out.push(sentence);
    }
    return out;
  }

  // Speaks `text` and resolves true once the voice has really finished, or false if it was
  // interrupted (replay, mic tap, new patient). Callers only start listening / play the next demo
  // clip on true. "Finished" comes from Chrome's end event or, because Chrome sometimes never
  // fires it, from the engine reporting silence; never from a guess based on text length (the
  // Google Hindi voice is slower than any fixed estimate, so clips started over the voice).
  async function speak(text) {
    await voicesReady;
    if (!text || !window.speechSynthesis) return true;
    const id = ++st.speakId;
    speechSynthesis.cancel();
    await sleep(60);  // let a cancelled utterance settle before queuing new ones
    if (id !== st.speakId) return false;
    st.speaking = true;
    micClass("speaking");
    const voice = pickVoice(st.lang);
    for (const part of speechPhrases(text)) {
      if (id !== st.speakId) return false;
      await speakOne(part, voice);
    }
    await sleep(250);  // tail of the audio after the last end event
    if (id !== st.speakId) return false;
    st.speaking = false;
    micClass("");
    return true;
  }

  function speakOne(part, voice) {
    return new Promise((resolve) => {
      const u = new SpeechSynthesisUtterance(part);
      if (voice) { u.voice = voice; u.lang = voice.lang; } else { u.lang = (VOICE_LANG[st.lang] || ["hi-IN"])[0]; }
      u.rate = 0.92;
      let finished = false;
      const started = performance.now();
      let quietTicks = 0;
      const finish = () => {
        if (finished) return;
        finished = true;
        clearInterval(poll);
        clearTimeout(cap);
        resolve();
      };
      u.onend = finish;
      u.onerror = finish;
      const poll = setInterval(() => {
        if (performance.now() - started < 1500) return;  // network voices take a moment to start
        if (!speechSynthesis.speaking && !speechSynthesis.pending) {
          if (++quietTicks >= 3) finish();
        } else {
          quietTicks = 0;
        }
      }, 200);
      const cap = setTimeout(finish, 30000);  // last resort so the kiosk can never freeze
      speechSynthesis.speak(u);
    });
  }

  function stopSpeaking() {
    st.speakId++;
    if (window.speechSynthesis) speechSynthesis.cancel();
    st.speaking = false;
  }
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));


  // ---------- mic in ----------
  async function ensureMic() {
    if (st.stream) return true;
    try {
      st.stream = await navigator.mediaDevices.getUserMedia({
        audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
      });
      st.ctx = new (window.AudioContext || window.webkitAudioContext)();
      const src = st.ctx.createMediaStreamSource(st.stream);
      st.analyser = st.ctx.createAnalyser();
      st.analyser.fftSize = 2048;
      src.connect(st.analyser);
      return true;
    } catch (e) {
      console.warn("mic error", e);
      return false;
    }
  }

  function rms() {
    const buf = new Float32Array(st.analyser.fftSize);
    st.analyser.getFloatTimeDomainData(buf);
    let sum = 0;
    for (const x of buf) sum += x * x;
    return Math.sqrt(sum / buf.length);
  }

  function pickMime() {
    for (const m of ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"]) {
      if (window.MediaRecorder && MediaRecorder.isTypeSupported(m)) return m;
    }
    return "";
  }

  async function listen(statusText) {
    if (st.listening || st.busy || !st.session) return;
    if (!(await ensureMic())) {
      setStatus(L().mic_denied);
      return;
    }
    if (st.ctx.state === "suspended") await st.ctx.resume();
    const mime = pickMime();
    const rec = new MediaRecorder(st.stream, mime ? { mimeType: mime } : undefined);
    const chunks = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    st.recorder = rec;
    st.listening = true;
    micClass("listening");
    setStatus(statusText || L().listening);

    const started = performance.now();
    let floor = null, speechMs = 0, lastVoice = 0, heardSpeech = false;
    let lastTick = started;

    const stop = (send) => {
      if (!st.listening) return;
      st.listening = false;
      clearInterval(loop);
      $("level-bar").style.width = "0";
      rec.onstop = () => {
        if (send && heardSpeech) {
          sendTurn(new Blob(chunks, { type: rec.mimeType || "audio/webm" }));
        } else if (send === false) {
          micClass("");
        } else {
          noSpeech();
        }
      };
      rec.stop();
    };
    st.stopListening = stop;

    const loop = setInterval(() => {
      const now = performance.now();
      const dt = now - lastTick;
      lastTick = now;
      const level = rms();
      $("level-bar").style.width = Math.min(100, level * 600) + "%";
      // Background noise = the quietest level seen (a patient who starts talking at once must not
      // become the "noise"), drifting up only slowly while nobody speaks.
      if (floor === null || level < floor) floor = level;
      const threshold = Math.min(0.04, Math.max(0.008, floor * 3));
      if (now - started < 300) return;
      if (level > threshold || (heardSpeech && level > threshold * 0.6)) {  // soft word endings count
        speechMs += dt;
        lastVoice = now;
        if (speechMs >= MIN_SPEECH_MS) heardSpeech = true;
      } else {
        floor = floor * 0.998 + level * 0.002;
      }
      const elapsed = now - started;
      if (heardSpeech && now - lastVoice > silenceLimit(speechMs)) stop(true);
      else if (elapsed > MAX_UTTERANCE_MS) stop(true);  // safety net only; audio so far is kept
      else if (!heardSpeech && elapsed > NO_SPEECH_MS) stop(true);
    }, 50);
    rec.start(250);
  }

  async function noSpeech() {
    st.misses += 1;
    micClass("");
    if (st.misses >= 2) {  // stop nagging; wait for a tap
      setStatus(L().tap);
      return;
    }
    if (await speak(st.prompt)) listen();
  }

  // ---------- server ----------
  async function sendTurn(blob, text) {
    st.busy = true;
    micClass("busy");
    // first answer while the speech model is still loading can take a minute: say so
    setStatus($("model-badge").hidden ? L().thinking : L().model);
    const fd = new FormData();
    fd.append("session_id", st.session);
    if (blob) fd.append("audio", blob, "utterance." + (blob.type.includes("mp4") ? "mp4" : "webm"));
    if (text) fd.append("text", text);
    try {
      const res = await fetch("/api/turn", { method: "POST", body: fd });
      if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
      const data = await res.json();
      st.busy = false;
      st.misses = 0;
      await render(data);
    } catch (e) {
      console.error(e);
      st.busy = false;
      micClass("");
      setStatus(L().error + (String(e.message || "").includes("unavailable") ? " (speech model)" : ""));
    }
  }

  async function startSession(lang) {
    clearTimers();
    stopSpeaking();
    st.lang = lang || "hi";
    applyI18n();
    $("start-status").textContent = "";
    if (!st.demo) {
      const micOk = await ensureMic();  // ask permission while we still have the user's tap
      if (!micOk) $("start-status").textContent = UI.hi.mic_denied + " · " + UI.en.mic_denied;
    }
    const fd = new FormData();
    fd.append("language", lang || "");
    const data = await (await fetch("/api/session", { method: "POST", body: fd })).json();
    st.session = data.session_id;
    $("heard").hidden = true;
    show("screen-convo");
    await render(data);
  }

  // ---------- rendering ----------
  function fieldValue(slot, v) {
    if (v === null || v === undefined || v === "") return "";
    if (slot === "gender") return L()[v] || v;
    if (slot === "duration_days") return L().days(Number(v));
    if (slot === "phone") return String(v).replace(/(\d{5})(\d+)/, "$1 $2");
    return String(v);
  }

  function renderFields(data) {
    const dl = $("fields");
    const prev = st.resp ? st.resp.slots : {};
    dl.innerHTML = "";
    for (const slot of FIELD_ORDER) {
      const dt = document.createElement("dt");
      dt.textContent = L().fields[slot];
      const dd = document.createElement("dd");
      const val = fieldValue(slot, data.slots[slot]);
      dd.textContent = val || "—";
      if (!val) dd.classList.add("empty");
      if (data.expected === slot) dd.classList.add("asking");
      if ((data.uncertain || []).includes(slot)) dd.classList.add("uncertain");
      if (val && prev[slot] !== data.slots[slot]) dd.classList.add("filled");
      dl.append(dt, dd);
    }
  }

  async function render(data) {
    if (data.language && data.language !== st.lang) {
      st.lang = data.language;
      applyI18n();
    }
    renderFields(data);
    st.resp = data;
    if (data.prompt) st.prompt = data.prompt;  // a "keep listening" reply has no new question
    if (data.transcript) {
      $("heard").hidden = false;
      $("heard").textContent = data.transcript;
    }
    if (data.llm === "error") {
      $("mode-badge").textContent = "LLM error — using offline rules";
      $("mode-badge").classList.remove("ok");
    }
    if (data.state === "EMERGENCY") return showEmergency(data);
    if (data.state === "DONE") return showDone(data);
    if (data.continue) {  // the patient paused mid-sentence: don't talk over them, keep listening
      setStatus(L().go_on);
      if (st.demo && st.demo.length) return playClip(st.demo.shift());
      return listen(L().go_on);
    }
    $("prompt").textContent = data.prompt;
    setStatus("");
    if (!(await speak(data.prompt))) return;  // interrupted: whoever interrupted decides what's next
    if ($("screen-convo").hidden) return;
    if (st.demo && st.demo.length) return playClip(st.demo.shift());
    st.demo = null;
    listen();
  }

  // Demo mode: a recorded clip replaces the mic, then goes through the same /api/turn pipeline.
  async function playClip(url) {
    micClass("listening");
    setStatus("▶ " + url.split("/").pop());
    const blob = await (await fetch(url)).blob();
    const audio = new Audio(URL.createObjectURL(blob));
    await new Promise((resolve) => { audio.onended = resolve; audio.onerror = resolve; audio.play().catch(resolve); });
    sendTurn(blob);
  }

  async function loadSamples() {
    try {
      const { scenarios } = await (await fetch("/api/samples")).json();
      if (!scenarios.length) return;
      $("demo-box").hidden = false;
      for (const sc of scenarios) {
        const b = document.createElement("button");
        b.textContent = sc.title;
        b.addEventListener("click", () => { st.demo = [...sc.clips]; startSession(sc.language); });
        $("demo-list").append(b);
      }
    } catch { /* demo is optional */ }
  }

  // ?record=1: record the demo clips listed in samples/manifest.json, saved with the right names.
  async function setupRecorder() {
    const manifest = await (await fetch("/samples/manifest.json")).json();
    $("recorder").hidden = false;
    for (const sc of manifest.scenarios) {
      const h = document.createElement("h3");
      h.textContent = sc.title;
      $("rec-list").append(h);
      for (const clip of sc.clips) {
        const row = document.createElement("div");
        row.className = "rec-row";
        row.innerHTML = `<button aria-label="record">●</button><div><span class="say"></span><code></code></div>`;
        row.querySelector(".say").textContent = clip.say;
        row.querySelector("code").textContent = clip.file;
        const btn = row.querySelector("button");
        let rec = null;
        btn.addEventListener("click", async () => {
          if (rec) { rec.stop(); return; }
          if (!(await ensureMic())) return alertless(L().mic_denied);
          const chunks = [];
          rec = new MediaRecorder(st.stream, pickMime() ? { mimeType: pickMime() } : undefined);
          rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
          rec.onstop = () => {
            const a = document.createElement("a");
            a.href = URL.createObjectURL(new Blob(chunks, { type: rec.mimeType }));
            a.download = clip.file;
            a.click();
            rec = null;
            btn.textContent = "✓";
            btn.classList.remove("on");
          };
          rec.start();
          btn.textContent = "■";
          btn.classList.add("on");
        });
        $("rec-list").append(row);
      }
    }
  }
  function alertless(msg) { $("start-status").textContent = msg; }

  async function showDone(data) {
    const v = data.visit;
    show("screen-done");
    $("token").textContent = v.token_no;
    $("dept").textContent = `${v.department_local} · ${v.token_label}`;
    $("directions").textContent = v.directions;
    $("qr").src = `/api/qr/${v.id}.png`;
    $("print").href = v.url;
    await speak(data.prompt);
    let left = 45;
    const tick = () => {
      $("countdown").textContent = `(${left})`;
      if (left-- <= 0) reset();
      else st.timers.push(setTimeout(tick, 1000));
    };
    tick();
  }

  async function showEmergency(data) {
    show("screen-emergency");
    $("em-title").textContent = L().em_title;
    $("em-sub").textContent = st.lang === "en" ? "Do not wait in the queue." : UI.en.em_title + " — do not wait in the queue";
    $("em-token").textContent = data.visit ? data.visit.token_label : "";
    $("em-where").textContent = data.visit ? data.visit.directions : "";
    $("em-flags").innerHTML = "";
    for (const f of data.red_flags) {
      const li = document.createElement("li");
      li.textContent = f.label;
      $("em-flags").append(li);
    }
    if (await speak(data.prompt)) await speak(data.prompt);
  }

  function clearTimers() {
    st.timers.forEach(clearTimeout);
    st.timers = [];
  }

  function reset() {
    clearTimers();
    if (st.listening && st.stopListening) st.stopListening(false);
    stopSpeaking();
    Object.assign(st, { session: null, resp: null, prompt: "", misses: 0, busy: false, listening: false, demo: null });
    st.lang = "hi";
    applyI18n();
    $("countdown").textContent = "";
    show("screen-start");
  }

  // ---------- events ----------
  document.querySelectorAll(".lang-btn").forEach((b) => b.addEventListener("click", () => startSession(b.dataset.lang)));
  $("start-mic").addEventListener("click", () => startSession(""));
  $("mic").addEventListener("click", () => {
    if (st.busy) return;
    if (st.listening) return st.stopListening(true);  // manual stop = send now
    if (st.speaking) stopSpeaking();  // tap while it talks = "I'm ready, listen now"
    st.misses = 0;
    listen();
  });
  const replay = async () => {
    if (st.listening && st.stopListening) st.stopListening(false);
    if (!(await speak(st.prompt)) || $("screen-convo").hidden) return;
    if (st.demo && st.demo.length) playClip(st.demo.shift());
    else listen();
  };
  $("replay").addEventListener("click", replay);
  $("replay-done").addEventListener("click", () => speak(st.prompt));
  for (const id of ["restart", "next-patient", "em-restart"]) $(id).addEventListener("click", reset);
  document.addEventListener("keydown", (e) => {  // space bar = mic, for keyboard / switch users
    if (e.code === "Space" && !$("screen-convo").hidden && e.target.tagName !== "INPUT") {
      e.preventDefault();
      $("mic").click();
    }
  });

  if (new URLSearchParams(location.search).has("debug")) {
    $("debug-form").hidden = false;
    $("debug-form").addEventListener("submit", (e) => {
      e.preventDefault();
      const t = $("debug-text").value.trim();
      if (!t || !st.session) return;
      if (st.listening && st.stopListening) st.stopListening(false);
      $("debug-text").value = "";
      sendTurn(null, t);
    });
  }

  if (new URLSearchParams(location.search).has("record")) setupRecorder();
  loadSamples();
  setupVoicePicker();
  fetch("/api/warmup", { method: "POST" }).catch(() => {});
  pollHealth();
})();

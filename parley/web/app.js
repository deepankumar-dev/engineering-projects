const $ = (s) => document.querySelector(s);
const api = async (path, opts = {}) => {
  const r = await fetch("/api" + path, opts);
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r;
};
const json = (body, method = "POST") => ({ method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const LANG_TAG = { English: "en-US", Spanish: "es-ES", French: "fr-FR", German: "de-DE", Japanese: "ja-JP", Hindi: "hi-IN", Tamil: "ta-IN", Italian: "it-IT" };
const TOPICS = ["Ordering food at a restaurant", "Introducing myself", "Asking for directions", "Shopping for clothes", "Booking a hotel", "Talking about my hobbies", "A job interview"];

let health = {}, session = null, state = "idle", amp = 0, abortTurn = null, speakGen = 0, startedAt = 0, timerId = null;

// ---------- tabs ----------
function show(tab) {
  document.querySelectorAll(".tab").forEach((t) => (t.hidden = t.id !== tab));
  document.querySelectorAll("nav button").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  if (tab === "review") loadCard();
  if (tab === "progress") loadProgress();
}
document.querySelectorAll("nav button").forEach((b) => (b.onclick = () => { if (session) return; show(b.dataset.tab); }));

// ---------- setup ----------
async function init() {
  health = await (await api("/health")).json();
  $("#language").innerHTML = health.languages.map((l) => `<option>${l}</option>`).join("");
  $("#language").value = "Spanish";
  $("#chips").innerHTML = TOPICS.map((t) => `<button type="button">${t}</button>`).join("");
  $("#chips").onclick = (e) => e.target.tagName === "BUTTON" && ($("#topic").value = e.target.textContent);
  $("#statusDots").innerHTML = [health.ollama, health.stt, health.tts].map((v) => `<span class="${v ? "ok" : ""}"></span>`).join("");
  if (!health.ollama) $("#setupMsg").textContent = "Ollama isn't running. Start it (ollama serve) and pull a model: ollama pull " + health.model;
  else if (!health.models.some((m) => m.startsWith(health.model))) $("#setupMsg").textContent = `Model missing: ollama pull ${health.model}`;
  else $("#setupMsg").textContent = health.stt ? "" : "Microphone needs local Whisper (pip install faster-whisper). Text mode works now.";
  refreshChips();
  show("setup");
}
async function refreshChips() {
  const p = await (await api("/progress")).json();
  $("#dueBadge").textContent = p.due_cards || "";
  $("#xpChip").textContent = `Lv ${p.level} · ${p.xp} XP · ${p.streak}🔥`;
}

$("#start").onclick = async () => {
  $("#start").disabled = true; $("#setupMsg").textContent = "Dialling…";
  try {
    const t0 = performance.now();
    const language = $("#language").value, topic = $("#topic").value;
    const r = await (await api("/session", json({ language, level: $("#level").value, native: $("#native").value, topic }))).json();
    session = { id: r.session_id, language, topic };
    $("#setupMsg").textContent = "";
    $("#captions").innerHTML = ""; $("#live").innerHTML = "";
    $("#call").hidden = false; $("#topicLbl").textContent = topic;
    $("#mic").disabled = !health.stt; $("#hands").disabled = !health.stt;
    startedAt = Date.now(); timerId = setInterval(tick, 1000); tick();
    addMsg("assistant", r.reply); showLive(r.reply);
    latency({ llm: performance.now() - t0 });
    await speakQueue([r.reply]);
  } catch (e) { $("#setupMsg").textContent = e.message; }
  $("#start").disabled = false;
};
const tick = () => { const s = Math.floor((Date.now() - startedAt) / 1000); $("#timer").textContent = String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); };

// ---------- transcript + live captions ----------
function addMsg(role, text) {
  const d = document.createElement("div");
  d.className = "msg " + role; d.textContent = text;
  $("#captions").append(d); $("#captions").scrollTop = 1e9;
  return d;
}
const showLive = (text, you) => { $("#live").innerHTML = (you ? `<span class="you">${esc(you)}</span>` : "") + esc(text); };
function latency(o) { $("#latency").textContent = Object.entries(o).map(([k, v]) => `${k} ${(v / 1000).toFixed(1)}s`).join(" · "); }

// ---------- a turn: stream the reply, speak it sentence by sentence ----------
const SENTENCE_END = /([^.!?。！？¡¿]*[.!?。！？]+["')\]]*)(\s+|$)/;
async function sendUserText(text, sttMs = 0) {
  text = text.trim();
  if (!session || !text) return;
  interrupt();
  const bubble = addMsg("user", text);
  const reply = addMsg("assistant", "…");
  setState("thinking"); showLive("…", text);
  const ctl = (abortTurn = new AbortController());
  const t0 = performance.now(); let firstAt = 0, buf = "", full = "", done = null, gen = ++speakGen;
  const queue = []; let speaking = null;
  const pump = async () => {                        // speak sentences in order while the rest is still generating
    if (speaking) return;
    while (queue.length && gen === speakGen) {
      speaking = speakOne(queue.shift()); await speaking;
      if (queue.length && gen === speakGen) await sleep(140 + Math.random() * 220);   // a breath between sentences
      speaking = null;
    }
  };
  const filler = chooseFiller();
  if (filler) { queue.push(filler); pump(); }
  try {
    const res = await fetch("/api/turn/stream", { ...json({ session_id: session.id, text }), signal: ctl.signal });
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || res.statusText);
    const reader = res.body.getReader(), dec = new TextDecoder(); let pending = "";
    while (true) {
      const { value, done: fin } = await reader.read();
      if (fin) break;
      pending += dec.decode(value, { stream: true });
      let nl;
      while ((nl = pending.indexOf("\n")) >= 0) {
        const line = pending.slice(0, nl); pending = pending.slice(nl + 1);
        if (!line.trim()) continue;
        const o = JSON.parse(line);
        if (o.error) throw new Error(o.error);
        if (o.delta) {
          if (!firstAt) firstAt = performance.now() - t0;
          buf += o.delta; full += o.delta;
          reply.textContent = full; showLive(full, text);
          let m;
          while ((m = buf.match(SENTENCE_END)) && m[0].trim()) { queue.push(m[1].trim()); buf = buf.slice(m[0].length); pump(); }
        }
        if (o.done) done = o;
      }
    }
    if (buf.trim()) { queue.push(buf.trim()); pump(); }
    latency({ ...(sttMs ? { stt: sttMs } : {}), "first words": firstAt, total: performance.now() - t0 });
    const fb = done ? fetchFeedback(done.user_turn_id, bubble) : null;
    while (queue.length || speaking) await new Promise((r) => setTimeout(r, 60));
    await fb;
    refreshChips();
  } catch (e) {
    if (e.name === "AbortError") return;
    reply.textContent = "⚠ " + e.message; showLive("⚠ " + e.message);
  } finally { if (session && gen === speakGen) setState("idle"); }
}
async function fetchFeedback(turnId, bubble) {
  try {
    const f = await (await api("/feedback", json({ session_id: session.id, turn_id: turnId }))).json();
    const d = document.createElement("div"); d.className = "fixbox";
    d.innerHTML = f.has_error ? `<b>Better:</b> ${esc(f.corrected)}<br>${esc(f.explanation)}` : "<b>✓</b> Sounds good";
    bubble.append(d);
    if (f.has_error) { const l = document.createElement("span"); l.className = "fix"; l.textContent = "Better: " + f.corrected; $("#live").append(l); }
  } catch { /* feedback is best-effort */ }
}
$("#textForm").onsubmit = (e) => { e.preventDefault(); const v = $("#textIn").value; $("#textIn").value = ""; sendUserText(v); };

// ---------- interruption (barge-in) ----------
function interrupt() {
  speakGen++; if (abortTurn) abortTurn.abort();
  speechSynthesis.cancel(); if (currentAudio) { currentAudio.pause(); currentAudio = null; }
  amp = 0;
}

// ---------- speech out: Piper if configured, else the OS's offline voices ----------
let currentAudio = null;
async function speakQueue(sentences) { const g = ++speakGen; for (const s of sentences) { if (g !== speakGen) return; await speakOne(s); } if (session && g === speakGen) setState("idle"); }
// Small spoken reactions, played instantly while the model is still thinking. Real people do this; it also hides latency.
const FILLERS = {
  Spanish: ["Mm-hm.", "Ah, vale.", "Ya veo.", "Claro.", "Ah, sí."], French: ["Mm-hm.", "Ah, d'accord.", "Je vois.", "Ah oui."],
  German: ["Mhm.", "Ah, okay.", "Verstehe.", "Ach so."], Italian: ["Mm-hm.", "Ah, capisco.", "Certo.", "Ah, già."],
  Hindi: ["हम्म।", "अच्छा।", "ठीक है।", "अच्छा, समझा।"], English: ["Mm-hm.", "Oh, okay.", "I see.", "Right."],
  Japanese: ["ああ、なるほど。", "うんうん。", "そうですか。"], Tamil: ["ம்ம்.", "ஓ, சரி.", "அப்படியா."],
};
const pick = (a) => a[Math.floor(Math.random() * a.length)];
let lastFiller = "";
function chooseFiller() {
  if (Math.random() < 0.3) return null;                      // not every turn, or it gets annoying
  const opts = (FILLERS[session?.language] || []).filter((f) => f !== lastFiller);
  return (lastFiller = opts.length ? pick(opts) : "");
}

// Best offline browser voice for a language: prefer local voices, skip anything that streams audio to a cloud service.
let voiceCache = {};
function bestVoice(tag) {
  if (voiceCache[tag]) return voiceCache[tag];
  const all = speechSynthesis.getVoices(), base = tag.split("-")[0];
  const cands = all.filter((v) => v.localService && v.lang.toLowerCase().startsWith(base));
  const v = cands.find((x) => x.lang === tag && /natural|neural|premium|enhanced/i.test(x.name)) || cands.find((x) => x.lang === tag) || cands[0] || null;
  if (v) voiceCache[tag] = v;
  return v;
}
if ("speechSynthesis" in window) speechSynthesis.onvoiceschanged = () => (voiceCache = {});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function speakOne(text) {
  setState("speaking");
  try {
    if (health.tts_languages?.includes(session?.language)) {
      const blob = await (await api("/tts", json({ text, language: session.language }))).blob();
      const audio = (currentAudio = new Audio(URL.createObjectURL(blob)));
      const ctx = new AudioContext(), src = ctx.createMediaElementSource(audio), an = ctx.createAnalyser();
      src.connect(an); an.connect(ctx.destination);
      const buf = new Uint8Array(an.frequencyBinCount);
      const loop = () => { an.getByteTimeDomainData(buf); amp = Math.max(...buf.map((v) => Math.abs(v - 128))) / 128; if (!audio.ended && !audio.paused) requestAnimationFrame(loop); };
      await new Promise((res) => { audio.onended = audio.onpause = res; audio.play().then(loop); });
      ctx.close();
    } else if ("speechSynthesis" in window) {
      await new Promise((res) => {
        const tag = LANG_TAG[session?.language] || "en-US", u = new SpeechSynthesisUtterance(text);
        u.lang = tag; const v = bestVoice(tag); if (v) u.voice = v;
        u.rate = 0.94 + Math.random() * 0.06; u.pitch = 0.98 + Math.random() * 0.06;   // tiny variation: less monotone
        u.onboundary = () => (amp = 0.9); u.onend = u.onerror = res;
        speechSynthesis.speak(u);
      });
    }
  } catch { /* speech is best-effort; captions are always shown */ } finally { amp = 0; }
}

// ---------- speech in ----------
let rec, chunks, micStream;
async function getMic() { return (micStream = micStream || (await navigator.mediaDevices.getUserMedia({ audio: true }))); }
async function transcribeBlob(blob) {
  setState("thinking");
  const fd = new FormData(); fd.append("audio", blob, "clip.webm"); fd.append("language", session.language);
  const t0 = performance.now();
  try {
    const { text } = await (await api("/stt", { method: "POST", body: fd })).json();
    if (!text) { setState("idle"); return; }
    sendUserText(text, performance.now() - t0);
  } catch (e) { showLive("⚠ " + e.message); setState("idle"); }
}
async function startRec() {
  if ($("#mic").disabled || rec?.state === "recording") return;
  interrupt();
  const stream = await getMic();
  rec = new MediaRecorder(stream); chunks = [];
  rec.ondataavailable = (e) => chunks.push(e.data);
  rec.onstop = () => { $("#mic").classList.remove("rec"); if (chunks.length) transcribeBlob(new Blob(chunks, { type: rec.mimeType })); };
  rec.start(); $("#mic").classList.add("rec"); setState("listening");
}
const stopRec = () => { if (rec && rec.state === "recording") rec.stop(); };
$("#mic").onpointerdown = startRec; $("#mic").onpointerup = $("#mic").onpointerleave = stopRec;

// hands-free: simple energy-based voice-activity detection (start on speech, send after a pause)
let vad = null;
async function toggleHands() {
  if (vad) { vad.stop(); vad = null; $("#hands").classList.remove("on"); setState("idle"); return; }
  const stream = await getMic(), ctx = new AudioContext(), an = ctx.createAnalyser(); an.fftSize = 1024;
  ctx.createMediaStreamSource(stream).connect(an);
  const buf = new Float32Array(an.fftSize); let r = null, c = [], talking = false, lastVoice = 0, alive = true, floor = 0.01;
  const loop = () => {
    if (!alive) return;
    an.getFloatTimeDomainData(buf);
    const rms = Math.sqrt(buf.reduce((a, v) => a + v * v, 0) / buf.length), now = performance.now();
    if (!talking) floor = floor * 0.98 + rms * 0.02;            // adapt to room noise
    const voice = rms > Math.max(0.03, floor * 3);
    if (voice) lastVoice = now;
    if (voice && !talking && state !== "thinking") {
      talking = true; interrupt(); c = []; r = new MediaRecorder(stream); r.ondataavailable = (e) => c.push(e.data);
      r.onstop = () => { const b = new Blob(c, { type: r.mimeType }); if (b.size > 4000) transcribeBlob(b); else setState("idle"); };
      r.start(); setState("listening");
    } else if (talking && now - lastVoice > 1300) { talking = false; r.stop(); }
    requestAnimationFrame(loop);
  };
  loop(); vad = { stop() { alive = false; if (r?.state === "recording") r.stop(); ctx.close(); } };
  $("#hands").classList.add("on"); setState("idle");
}
$("#hands").onclick = () => toggleHands().catch((e) => showLive("⚠ " + e.message));

// ---------- camera self-view (local only, never uploaded) ----------
let camStream = null;
$("#cam").onclick = async () => {
  if (camStream) { camStream.getTracks().forEach((t) => t.stop()); camStream = null; $("#self").hidden = true; $("#cam").classList.remove("on"); return; }
  try { camStream = await navigator.mediaDevices.getUserMedia({ video: true }); $("#self").srcObject = camStream; $("#self").hidden = false; $("#cam").classList.add("on"); }
  catch (e) { showLive("⚠ Camera unavailable: " + e.message); }
};
$("#kb").onclick = () => { const f = $("#textForm"); f.hidden = !f.hidden; $("#kb").classList.toggle("on", !f.hidden); if (!f.hidden) $("#textIn").focus(); };
$("#tx").onclick = () => { const d = $("#drawer"); d.hidden = !d.hidden; $("#tx").classList.toggle("on", !d.hidden); };

// ---------- end call + summary ----------
$("#hang").onclick = async () => {
  const sid = session.id; interrupt();
  if (vad) toggleHands(); if (camStream) $("#cam").click();
  clearInterval(timerId); session = null; $("#call").hidden = true; $("#drawer").hidden = true; $("#textForm").hidden = true;
  $("#tx").classList.remove("on"); $("#kb").classList.remove("on");
  $("#sheet").innerHTML = "<h2>Nice work</h2><p class='hint'>Summing up your call…</p>"; $("#modal").hidden = false;
  try {
    const s = await (await api(`/session/${sid}/summary`)).json();
    const fixes = s.fixes.map((f) => `<div class="fixitem"><s>${esc(f.said)}</s><br><b>${esc(f.better)}</b><br><span class="hint">${esc(f.why)}</span></div>`).join("") || "<p class='hint'>No mistakes spotted — great job.</p>";
    $("#sheet").innerHTML = `<h2>Call summary</h2><div class="row"><div><b>${s.turns}</b>messages</div><div><b>${Math.max(1, Math.round(s.seconds / 60))}m</b>talked</div><div><b>+${s.xp_earned}</b>XP</div></div>
      <h3 class="sub">To review</h3>${fixes}${s.tips ? `<h3 class="sub">Next steps</h3><p>${esc(s.tips).replace(/\n/g, "<br>")}</p>` : ""}
      <button class="primary" id="closeSheet">Done</button>`;
    $("#closeSheet").onclick = () => { $("#modal").hidden = true; refreshChips(); show("setup"); };
  } catch { $("#sheet").innerHTML = "<h2>Call ended</h2><button class='primary' id='closeSheet'>Done</button>"; $("#closeSheet").onclick = () => { $("#modal").hidden = true; show("setup"); }; }
  setState("idle");
};

// ---------- "Sol": an original animated tutor character (no lip-sync model; mouth follows audio energy) ----------
function setState(s) { state = s; $("#state").textContent = { idle: "your turn", listening: "listening…", thinking: "thinking…", speaking: "speaking" }[s] || s; }
let blink = 0, nextBlink = 2, gaze = 0;
(function draw() {
  const c = $("#face"); if (!c) return;
  const g = c.getContext("2d"), t = performance.now() / 1000, W = 480, cx = 240, cy = 250;
  g.clearRect(0, 0, W, W);
  const hue = { idle: 262, listening: 20, thinking: 200, speaking: 40 }[state] ?? 262;
  const bob = Math.sin(t * 1.6) * 5 + (state === "speaking" ? Math.sin(t * 9) * 2 * amp : 0);
  // glow
  const gl = g.createRadialGradient(cx, cy, 40, cx, cy, 230); gl.addColorStop(0, `hsla(${hue},90%,62%,.35)`); gl.addColorStop(1, `hsla(${hue},90%,50%,0)`);
  g.fillStyle = gl; g.fillRect(0, 0, W, W);
  // head: a soft rounded blob with a little antenna-leaf on top (original design)
  g.save(); g.translate(0, bob);
  const body = g.createLinearGradient(0, 110, 0, 400); body.addColorStop(0, `hsl(${hue},85%,70%)`); body.addColorStop(1, `hsl(${hue + 30},80%,52%)`);
  g.fillStyle = body; g.beginPath(); g.ellipse(cx, cy, 150, 138, 0, 0, 7); g.fill();
  g.strokeStyle = `hsl(${hue + 30},70%,40%)`; g.lineWidth = 5; g.beginPath(); g.moveTo(cx, 115); g.quadraticCurveTo(cx + 20, 70 + Math.sin(t * 2) * 6, cx + 46, 78); g.stroke();
  g.fillStyle = `hsl(${hue + 90},90%,65%)`; g.beginPath(); g.ellipse(cx + 50, 76, 18, 11, -0.5, 0, 7); g.fill();
  // cheeks
  g.fillStyle = "rgba(255,255,255,.18)"; [[-92, 30], [92, 30]].forEach(([dx, dy]) => { g.beginPath(); g.ellipse(cx + dx, cy + dy, 22, 14, 0, 0, 7); g.fill(); });
  // eyes (blink + look around; they widen while listening)
  if (t > nextBlink) { blink = 1; nextBlink = t + 2 + Math.random() * 3; }
  blink = Math.max(0, blink - 0.12);
  gaze += ((state === "thinking" ? Math.sin(t * 1.4) * 10 : 0) - gaze) * 0.1;
  const eyeH = (state === "listening" ? 34 : 28) * (1 - Math.sin(blink * Math.PI) * 0.95);
  [-56, 56].forEach((dx) => {
    g.fillStyle = "#fff"; g.beginPath(); g.ellipse(cx + dx, cy - 22, 24, Math.max(2, eyeH), 0, 0, 7); g.fill();
    g.fillStyle = "#1d1233"; g.beginPath(); g.ellipse(cx + dx + gaze, cy - 22, 11, Math.max(1, eyeH * 0.5), 0, 0, 7); g.fill();
  });
  // mouth: opens with the audio energy while speaking, small smile otherwise
  const open = state === "speaking" ? 6 + amp * 42 : 4;
  g.fillStyle = "#3a1233"; g.beginPath();
  if (open > 8) g.ellipse(cx, cy + 62, 34 + amp * 10, open, 0, 0, 7);
  else { g.moveTo(cx - 34, cy + 56); g.quadraticCurveTo(cx, cy + 82, cx + 34, cy + 56); g.quadraticCurveTo(cx, cy + 70, cx - 34, cy + 56); }
  g.fill();
  g.restore();
  amp *= 0.9; requestAnimationFrame(draw);
})();

// ---------- review (spaced repetition) ----------
async function loadCard() {
  const cards = await (await api("/cards/due")).json();
  refreshChips();
  if (!cards.length) { $("#card").innerHTML = "<p>Nothing due 🎉 Mistakes from your calls will show up here.</p>"; return; }
  const c = cards[0];
  $("#card").innerHTML = `<div class="hint">${cards.length} due</div><div class="front">${esc(c.front)}</div>
    <button id="reveal" class="primary" style="margin-top:1rem">Show correction</button><div id="ans" hidden><div class="back">${esc(c.back)}</div><p class="hint">${esc(c.note || "")}</p>
    <div class="rate"><button data-g="1">Forgot</button><button data-g="3">Hard</button><button data-g="4">Good</button><button data-g="5">Easy</button></div></div>`;
  $("#reveal").onclick = () => { $("#reveal").hidden = true; $("#ans").hidden = false; };
  $("#ans").onclick = async (e) => { if (e.target.dataset.g) { await api(`/cards/${c.id}/grade`, json({ grade: +e.target.dataset.g })); loadCard(); } };
}

// ---------- progress ----------
async function loadProgress() {
  const p = await (await api("/progress")).json();
  const pct = Math.min(100, Math.round((p.today / p.goal) * 100));
  $("#stats").innerHTML = `<div class="stat"><b>${p.streak}🔥</b>day streak</div>
    <div class="stat"><b>${p.today}/${p.goal}</b>today<div class="bar2"><i style="width:${pct}%"></i></div></div>
    <div class="stat"><b>Lv ${p.level}</b>${p.xp} XP<div class="bar2"><i style="width:${(p.xp_into_level / 200) * 100}%"></i></div></div>
    <div class="stat"><b>${p.due_cards}</b>cards due</div>`;
  $("#cal").innerHTML = p.calendar.map((d, i) => `<i title="${d.day}: ${d.turns} messages" class="${d.turns >= p.goal ? "l3" : d.turns >= Math.ceil(p.goal / 2) ? "l2" : d.turns ? "l1" : ""} ${i === 27 ? "today" : ""}"></i>`).join("");
  $("#goal").value = p.goal;
}
$("#goal").onchange = async () => { await api("/goal", json({ daily_goal: +$("#goal").value }, "PUT")); loadProgress(); };

init().catch((e) => ($("#setupMsg").textContent = "Server error: " + e.message));

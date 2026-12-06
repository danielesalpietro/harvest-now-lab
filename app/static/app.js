"use strict";

const $ = (id) => document.getElementById(id);
let ws = null;
let ready = false;
let lastEstimate = null;
let realTimerHandle = null;
let realTimerStart = 0;

// ------------------------------------------------------------------ setup UI
async function loadOptions() {
  const r = await fetch("/api/keysizes");
  const data = await r.json();
  const ks = $("keysize");
  data.sizes.forEach(s => {
    const o = document.createElement("option");
    o.value = s.bits; o.textContent = s.label; ks.appendChild(o);
  });
  ks.value = "48";

  const hw = $("hardware");
  Object.entries(data.hardware).forEach(([key, v]) => {
    const o = document.createElement("option");
    o.value = key; o.textContent = v.label;
    o.dataset.gpu = v.use_gpu ? "1" : "0";
    o.dataset.workers = v.workers;
    hw.appendChild(o);
  });
  hw.value = "laptop-4core";
  syncWorkers();
  hw.addEventListener("change", syncWorkers);
}

function syncWorkers() {
  const opt = $("hardware").selectedOptions[0];
  $("workers").value = opt.dataset.workers;
}

function currentHardware() {
  const opt = $("hardware").selectedOptions[0];
  return {
    use_gpu: opt.dataset.gpu === "1",
    workers: Math.max(1, parseInt($("workers").value || "1", 10)),
  };
}

// ------------------------------------------------------------------ websocket
function connect() {
  if (ws) { try { ws.close(); } catch (e) {} ws = null; }
  ready = false;
  const bits = $("keysize").value;
  setStatus(`Genero una chiave RSA-${bits} e avvio l'handshake…`, "");
  resetPanes();

  const proto = location.protocol === "https:" ? "wss" : "ws";
  ws = new WebSocket(`${proto}://${location.host}/ws?bits=${bits}`);

  ws.onmessage = (ev) => handle(JSON.parse(ev.data));
  ws.onclose = () => { if (ready) setStatus("Connessione chiusa.", "warn"); };
  ws.onerror = () => setStatus("Errore di connessione WebSocket.", "err");
}

function handle(m) {
  switch (m.type) {
    case "ready": onReady(m); break;
    case "relay": onRelay(m); break;
    case "attack_started": onAttackStarted(m); break;
    case "attack_done": onAttackDone(m); break;
    case "error": setStatus("Errore: " + m.msg, "err"); break;
  }
}

function onReady(m) {
  ready = true;
  $("aliceText").disabled = false;
  $("attack").disabled = false;
  $("accelerate").disabled = true;
  $("attackPanel").classList.add("hidden");

  const nShort = shorten(m.pub.n);
  const cShort = shorten(m.capsule_c);
  $("eveWire").innerHTML =
    `<div class="frame last"><span style="color:var(--dim)">chiave pubblica n = </span>${nShort}\n` +
    `<span style="color:var(--dim)">e = </span>${m.pub.e}\n` +
    `<span style="color:var(--dim)">capsula intercettata c = </span>${cShort}</div>`;
  const kind = m.real
    ? `chiave piccola: Eve può fattorizzarla DAVVERO (cronometro reale).`
    : `chiave oltre ${m.real_max_bits} bit: attacco stimato (cronometro virtuale).`;
  setStatus(`Handshake completato · RSA-${m.bits} · ${kind}`, "ok");
  $("aliceText").focus();
}

function onRelay(m) {
  $("bobText").textContent = m.bob;
  const wire = $("eveWire");
  const div = document.createElement("div");
  div.className = "frame last";
  div.textContent = `#${m.seq}  ${m.eve_ct}`;
  // declassa i precedenti
  wire.querySelectorAll(".frame.last").forEach(f => f.classList.remove("last"));
  wire.appendChild(div);
  // tieni solo gli ultimi ~40 a video
  while (wire.children.length > 40) wire.removeChild(wire.firstChild);
  wire.scrollTop = wire.scrollHeight;

  $("aliceMeta").textContent = `inviati ${m.seq} pacchetti · chiave AES attiva`;
  $("bobMeta").textContent = `ricevuto pacchetto #${m.seq} · decifrato ✓`;
  $("eveMeta").textContent = `pacchetti intercettati: ${m.frames} · ${m.bytes} byte/pacchetto`;
}

// ------------------------------------------------------------------ text flow
let debounce = null;
function onType() {
  if (!ready || !ws || ws.readyState !== 1) return;
  clearTimeout(debounce);
  const value = $("aliceText").value;
  debounce = setTimeout(() => ws.send(JSON.stringify({ type: "text", value })), 110);
}

// ------------------------------------------------------------------ attacco
function launchAttack(accelerate) {
  if (!ready || !ws) return;
  const hw = currentHardware();
  $("attackPanel").classList.remove("hidden");
  $("reveal").className = "reveal-body";
  $("reveal").textContent = "attacco in corso…";
  $("bar").style.width = "0%";
  ws.send(JSON.stringify({ type: "attack", ...hw, accelerate }));
}

function onAttackStarted(m) {
  lastEstimate = m.estimate;
  const mode = $("attackMode");
  mode.className = "attack-mode " + m.mode;
  mode.textContent = m.mode === "real" ? "Attacco REALE — fattorizzazione in corso" :
                                          "Attacco STIMATO — chiave troppo grande per il calcolo diretto";
  const hw = m.estimate.use_gpu ? `${m.estimate.workers}× GPU` : `${m.estimate.workers}× core CPU`;
  $("attackSub").textContent = m.mode === "real"
    ? "Eve scompone n nei due primi p·q, poi ricostruisce la chiave privata."
    : `Tempo di parete stimato con ${hw} (modello GNFS).`;
  $("costYears").textContent = fmtCoreYears(m.estimate.core_years);
  $("costHw").textContent = hw;

  stopRealTimer();
  if (m.mode === "real") {
    $("timerLabel").textContent = "tempo reale";
    startRealTimer();
  } else {
    $("timerLabel").textContent = "tempo stimato";
    $("timer").textContent = m.estimate.human;
  }
}

function onAttackDone(m) {
  const reveal = $("reveal");
  if (m.mode === "real") {
    stopRealTimer();
    if (m.success) {
      $("timer").textContent = fmtClock(m.seconds * 1000);
      $("bar").style.width = "100%";
      reveal.className = "reveal-body success";
      reveal.innerHTML =
        `<div class="lbl">✔ chiave privata ricostruita in ${m.seconds.toFixed(3)} s</div>\n` +
        `<div class="lbl">p = </div>${shorten(m.p)}\n` +
        `<div class="lbl">q = </div>${shorten(m.q)}\n\n` +
        `<div class="lbl">messaggio decifrato da Eve (${m.frames} pacchetti):</div>\n` +
        `«${escapeHtml(m.plaintext)}»`;
      setStatus("Eve ha rotto la chiave e letto il traffico. Chiave troppo debole!", "err");
    } else {
      reveal.className = "reveal-body fail";
      reveal.textContent = m.note || "Attacco non riuscito.";
      $("bar").style.width = "100%";
      setStatus(m.note || "Attacco non riuscito.", "warn");
    }
    return;
  }

  // ----- modalità virtuale -----
  if (!m.success) {
    $("bar").style.width = "100%";
    if (m.can_accelerate) {
      $("accelerate").disabled = false;
      reveal.className = "reveal-body";
      reveal.innerHTML = `${escapeHtml(m.note)}`;
      setStatus("Chiave resistente: servirebbe " + m.estimate_human + ".", "warn");
    } else {
      $("accelerate").disabled = true;
      reveal.className = "reveal-body fail";
      reveal.innerHTML = `🛡️ ${escapeHtml(m.note)}`;
      setStatus("Chiave sicura: " + m.estimate_human + ". Dati illeggibili.", "ok");
    }
    return;
  }

  // simulazione accelerata riuscita: anima il cronometro virtuale, poi rivela
  animateVirtualClock(lastEstimate.wall_seconds, () => {
    reveal.className = "reveal-body success";
    reveal.innerHTML =
      `<div class="lbl">⏱️ tempo che sarebbe servito: ${m.estimate_human}</div>\n` +
      `<div class="lbl">(simulazione accelerata)</div>\n\n` +
      `<div class="lbl">p = </div>${shorten(m.p)}\n` +
      `<div class="lbl">q = </div>${shorten(m.q)}\n\n` +
      `<div class="lbl">messaggio che Eve avrebbe ottenuto:</div>\n` +
      `«${escapeHtml(m.plaintext)}»`;
    setStatus("Simulazione: con abbastanza tempo la chiave cadrebbe (" + m.estimate_human + ").", "warn");
  });
}

// ------------------------------------------------------------------ timers
function startRealTimer() {
  realTimerStart = performance.now();
  realTimerHandle = setInterval(() => {
    $("timer").textContent = fmtClock(performance.now() - realTimerStart);
  }, 37);
}
function stopRealTimer() {
  if (realTimerHandle) { clearInterval(realTimerHandle); realTimerHandle = null; }
}

// cronometro virtuale: spazza da 0 al tempo stimato su scala log in ~3.5s reali
function animateVirtualClock(wallSeconds, done) {
  const T = 3500, t0 = performance.now();
  const logMax = Math.log10(Math.max(wallSeconds, 1) + 1);
  const bar = $("bar");
  const tick = () => {
    const frac = Math.min(1, (performance.now() - t0) / T);
    const cur = Math.pow(10, logMax * frac) - 1;
    $("timer").textContent = humanizeJS(cur);
    bar.style.width = (frac * 100).toFixed(1) + "%";
    if (frac < 1) requestAnimationFrame(tick);
    else { $("timer").textContent = lastEstimate ? lastEstimate.human : humanizeJS(wallSeconds); done(); }
  };
  requestAnimationFrame(tick);
}

// ------------------------------------------------------------------ helpers
const SPY = 365 * 24 * 3600, AGE = 1.38e10;
function humanizeJS(sec) {
  if (sec < 1) return (sec * 1000).toFixed(0) + " ms";
  const units = [["secondi",1],["minuti",60],["ore",3600],["giorni",86400],
                 ["anni",SPY],["secoli",SPY*100],["millenni",SPY*1000]];
  const years = sec / SPY;
  if (years > AGE) return "≈ " + sci(years / AGE) + " × età dell'universo";
  let name = "secondi", div = 1;
  for (const [n, d] of units) { if (sec >= d) { name = n; div = d; } else break; }
  const v = sec / div;
  if (v >= 1000) return sci(v) + " " + name;
  if (v >= 100) return v.toFixed(0) + " " + name;
  if (v >= 10) return v.toFixed(1) + " " + name;
  return v.toFixed(2) + " " + name;
}
function sci(x) {
  if (x < 1e3) return x.toFixed(1);
  if (x < 1e6) return (x/1e3).toFixed(1) + " mila";
  if (x < 1e9) return (x/1e6).toFixed(1) + " milioni";
  if (x < 1e12) return (x/1e9).toFixed(1) + " miliardi";
  const e = Math.floor(Math.log10(x));
  return (x/Math.pow(10,e)).toFixed(1) + "×10^" + e;
}
function fmtCoreYears(cy) {
  if (cy < 1/SPY*1000) return "trascurabile";
  if (cy < 1) return (cy*SPY).toFixed(0) + " core-secondi";
  return sci(cy) + " core-anni";
}
function fmtClock(ms) {
  const s = ms / 1000, m = Math.floor(s / 60), rem = s - m * 60;
  return String(m).padStart(2,"0") + ":" + rem.toFixed(3).padStart(6,"0");
}
function shorten(s) { s = String(s); return s.length > 44 ? s.slice(0,20)+"…"+s.slice(-18)+" ("+s.length+" cifre)" : s; }
function escapeHtml(s){return String(s).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}
function setStatus(t, cls){ const el=$("status"); el.textContent=t; el.className="status "+(cls||""); }
function resetPanes(){ $("aliceText").value=""; $("bobText").textContent=""; $("eveWire").innerHTML="";
  $("aliceMeta").textContent="—"; $("bobMeta").textContent="—"; $("eveMeta").textContent="pacchetti: 0";
  $("aliceText").disabled=true; $("attack").disabled=true; $("accelerate").disabled=true; }

// ------------------------------------------------------------------ wiring
$("connect").addEventListener("click", connect);
$("attack").addEventListener("click", () => launchAttack(false));
$("accelerate").addEventListener("click", () => launchAttack(true));
$("aliceText").addEventListener("input", onType);
loadOptions();

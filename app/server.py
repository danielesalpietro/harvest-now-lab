"""
server.py — orchestratore della demo (FastAPI + WebSocket).

Modella tre ruoli come entità separate con stato proprio:
  * BOB  possiede la chiave privata RSA e la pubblica.
  * ALICE incapsula un segreto di sessione verso Bob e cifra il testo (AES-GCM).
  * EVE   è sul "filo": registra l'incapsulamento e ogni pacchetto cifrato,
          e prova a rompere RSA offline.

Il browser mostra i tre pannelli; il server tiene lo stato crittografico reale.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import pathlib

from . import crypto_engine as ce
from . import estimator as est
from . import gpu_engine as ge

STATIC_DIR = pathlib.Path(__file__).parent / "static"
REAL_MAX_BITS = est.DEFAULT_REAL_MAX_BITS   # oltre questa soglia -> cronometro virtuale
REAL_TIME_BUDGET_S = 90.0                    # tetto per un attacco "reale"
MAX_FRAMES = 500                             # pacchetti conservati da Eve
FEASIBLE_YEARS = 100.0                       # orizzonte pratico di un attaccante reale

# --- limiti per una demo esposta in rete (regolabili con variabili d'ambiente) --- #
MAX_KEY_BITS = 2048                                               # chiave più grande generabile
MAX_SESSIONS = int(os.environ.get("MAX_SESSIONS", "64"))          # connessioni contemporanee
MAX_TEXT_CHARS = int(os.environ.get("MAX_TEXT_CHARS", "4000"))    # lunghezza del messaggio di Alice
CPU_ATTACK_SLOTS = int(os.environ.get("CPU_ATTACK_SLOTS", "2"))   # fattorizzazioni CPU contemporanee
_active_ws = 0
_cpu_attacks = 0

app = FastAPI(title="RSA Hybrid Crypto Demo")


def real_engine(bits: int) -> Optional[str]:
    """Con cosa Eve può fattorizzare DAVVERO una chiave di 'bits' bit (None = solo stima)."""
    if bits <= REAL_MAX_BITS:
        return "cpu"
    if ge.supports(bits):
        return "gpu"
    return None


def gpu_summary() -> Optional[dict]:
    info = ge.detect()
    if info is None:
        return None
    return {"name": info.name, "memory_mb": info.memory_mb,
            "min_bits": ge.GPU_MIN_BITS, "max_bits": ge.GPU_MAX_BITS}


# --------------------------------------------------------------------------- #
#  Stato di sessione
# --------------------------------------------------------------------------- #

@dataclass
class Frame:
    seq: int
    nonce: str
    ct: str


@dataclass
class Session:
    sid: str
    bits: int
    bob_key: ce.RSAKey                 # Bob: chiave completa (priv+pub)
    alice_secret: int                  # Alice: segreto di sessione
    capsule_c: int                     # incapsulamento RSA intercettato da Eve
    alice_key: bytes                   # chiave AES di Alice
    bob_key_sym: bytes                 # chiave AES ricavata da Bob (deve combaciare)
    frames: List[Frame] = field(default_factory=list)
    seq: int = 0


SESSIONS: Dict[str, Session] = {}


def new_session(bits: int) -> Session:
    bob = ce.generate_key(bits)
    cap = ce.encapsulate(bob.public)              # Alice sceglie s e lo incapsula
    bob_side = ce.decapsulate(bob, cap["c"])      # Bob ricava la stessa chiave
    sid = uuid.uuid4().hex[:12]
    sess = Session(
        sid=sid,
        bits=bob.bits,
        bob_key=bob,
        alice_secret=cap["s"],
        capsule_c=cap["c"],
        alice_key=cap["key"],
        bob_key_sym=bob_side["key"],
    )
    SESSIONS[sid] = sess
    return sess


# --------------------------------------------------------------------------- #
#  HTTP
# --------------------------------------------------------------------------- #

@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/health")
async def health():
    return {"ok": True, "real_max_bits": REAL_MAX_BITS, "gpu": gpu_summary(),
            "sessions": _active_ws, "max_sessions": MAX_SESSIONS}


@app.get("/api/keysizes")
async def keysizes():
    """Opzioni per la tendina del tipo di chiave."""
    catalog = [
        (48,   "giocattolo"),
        (64,   "giocattolo"),
        (96,   "giocattolo"),
        (128,  "giocattolo, lenta"),
        (256,  "debole"),
        (512,  "storica"),
        (768,  "rotta 2009"),
        (896,  "record 2026"),
        (1024, "dismessa"),
        (2048, "sicura"),
    ]
    # con la GPU compaiono anche le taglie intermedie che può rompere davvero
    if ge.detect() is not None:
        known = {bits for bits, _ in catalog}
        catalog += [(b, "debole") for b in ge.GPU_DEMO_BITS
                    if b not in known and ge.supports(b)]
        catalog.sort()

    how = {"cpu": "reale", "gpu": "reale su GPU", None: "stima"}
    sizes = []
    for bits, tag in catalog:
        engine = real_engine(bits)
        sizes.append({
            "bits": bits,
            "label": f"RSA-{bits} ({tag} · {how[engine]})",
            "real": engine is not None,
            "engine": engine,
        })
    return {"sizes": sizes, "hardware": est.HARDWARE_PRESETS, "gpu": gpu_summary()}


# --------------------------------------------------------------------------- #
#  WebSocket: handshake + flusso di testo + attacco
# --------------------------------------------------------------------------- #

@app.websocket("/ws")
async def ws(websocket: WebSocket):
    global _active_ws
    await websocket.accept()
    if _active_ws >= MAX_SESSIONS:
        await websocket.send_json({"type": "error",
                                   "msg": "Troppe sessioni aperte su questa demo: riprova tra poco."})
        await websocket.close()
        return
    _active_ws += 1
    try:
        await _serve(websocket)
    finally:
        _active_ws -= 1


async def _serve(websocket: WebSocket):
    try:
        bits = int(websocket.query_params.get("bits", "48"))
    except ValueError:
        bits = 48
    bits = max(16, min(MAX_KEY_BITS, bits))

    try:
        sess = await asyncio.to_thread(new_session, bits)
    except Exception as exc:  # generazione fallita
        await websocket.send_json({"type": "error", "msg": f"Generazione chiave fallita: {exc}"})
        await websocket.close()
        return

    # preview della stima di default (1 GPU) solo a scopo informativo
    preview = est.estimate(sess.bits, use_gpu=False, workers=4)
    await websocket.send_json({
        "type": "ready",
        "sid": sess.sid,
        "bits": sess.bits,
        "pub": {"n": str(sess.bob_key.n), "e": sess.bob_key.e},
        "capsule_c": str(sess.capsule_c),
        "real": real_engine(sess.bits) is not None,
        "engine": real_engine(sess.bits),
        "gpu": gpu_summary(),
        "real_max_bits": REAL_MAX_BITS,
        "preview_cpu4": {"human": preview.human,
                         "core_years": preview.total_cpu_core_years},
    })

    try:
        while True:
            data = await websocket.receive_json()
            kind = data.get("type")

            if kind == "text":
                await handle_text(websocket, sess, data.get("value", ""))
            elif kind == "attack":
                await handle_attack(websocket, sess, data)
            elif kind == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        SESSIONS.pop(sess.sid, None)
    except Exception as exc:  # pragma: no cover
        try:
            await websocket.send_json({"type": "error", "msg": str(exc)})
        except Exception:
            pass
        SESSIONS.pop(sess.sid, None)


async def handle_text(websocket: WebSocket, sess: Session, value: str):
    """Alice cifra -> il pacchetto va sul filo -> Bob decifra, Eve intercetta."""
    value = str(value)[:MAX_TEXT_CHARS]
    box = ce.aes_encrypt(sess.alice_key, value)      # Alice (chiave AES di Alice)
    sess.seq += 1
    frame = Frame(seq=sess.seq, nonce=box["nonce"], ct=box["ct"])
    sess.frames.append(frame)
    if len(sess.frames) > MAX_FRAMES:
        sess.frames = sess.frames[-MAX_FRAMES:]

    # Bob decifra con la SUA chiave ricavata (prova che il canale funziona)
    bob_plain = ce.aes_decrypt(sess.bob_key_sym, box["nonce"], box["ct"])

    await websocket.send_json({
        "type": "relay",
        "seq": frame.seq,
        "bob": bob_plain,            # ciò che vede Bob
        "eve_ct": box["ct"],         # ciò che vede Eve: solo ciphertext
        "frames": len(sess.frames),
        "bytes": len(box["ct"]) // 2,
    })


async def handle_attack(websocket: WebSocket, sess: Session, data: dict):
    accelerate = bool(data.get("accelerate", False))
    # hardware simulato: preset del catalogo + numero di unità (conta solo per le stime)
    hw = est.resolve_hardware(data.get("hardware"), data.get("count"))

    e = est.estimate(sess.bits, use_gpu=hw["use_gpu"], workers=hw["workers"],
                     model=hw["model"], available_qubits=hw["qubits"])
    engine = real_engine(sess.bits)
    real = engine is not None

    await websocket.send_json({
        "type": "attack_started",
        "mode": "real" if real else "virtual",
        "engine": engine,
        "gpu": gpu_summary() if engine == "gpu" else None,
        "bits": sess.bits,
        "estimate": {
            "wall_seconds": e.wall_seconds,
            "human": e.human,
            "core_years": e.total_cpu_core_years,
            "beyond_universe": e.beyond_universe,
            "use_gpu": hw["use_gpu"],
            "workers": hw["workers"],
            "gpu_equiv": e.gpu_equiv_per_device,
            "model": e.model,
            "qubits": e.qubits,
            "available_qubits": e.available_qubits,
            "feasible": e.feasible,
            "kind": hw["kind"],
            "count": hw["count"],
            "hardware_label": hw["label"],
            "note": hw["note"],
        },
    })

    if engine == "gpu":
        await _attack_real_gpu(websocket, sess)
    elif real:
        await _attack_real(websocket, sess)
    else:
        await _attack_virtual(websocket, sess, e, accelerate)


def _release_cpu_slot(job: "asyncio.Future") -> None:
    global _cpu_attacks
    _cpu_attacks -= 1
    if not job.cancelled():
        job.exception()          # consuma l'eventuale eccezione: nessun avviso a fine thread


async def _attack_real(websocket: WebSocket, sess: Session):
    """Fattorizzazione VERA del modulo, con cronometro reale."""
    global _cpu_attacks
    if _cpu_attacks >= CPU_ATTACK_SLOTS:
        await websocket.send_json({
            "type": "attack_done", "success": False, "mode": "real",
            "note": "Troppi attacchi in corso su questa macchina: riprova tra qualche secondo.",
        })
        return

    # Il thread non si può interrompere: lo slot torna libero solo quando finisce
    # davvero, anche se nel frattempo è scaduto il budget di tempo.
    _cpu_attacks += 1
    job = asyncio.ensure_future(asyncio.to_thread(ce.factor_modulus, sess.bob_key.n))
    job.add_done_callback(_release_cpu_slot)
    try:
        fr = await asyncio.wait_for(asyncio.shield(job), timeout=REAL_TIME_BUDGET_S)
    except asyncio.TimeoutError:
        await websocket.send_json({
            "type": "attack_done",
            "success": False,
            "mode": "real",
            "note": f"Superato il budget di {REAL_TIME_BUDGET_S:.0f}s per la "
                    f"fattorizzazione reale: la chiave è troppo grande per questa macchina.",
        })
        return

    if not fr.ok:
        await websocket.send_json({"type": "attack_done", "success": False,
                                   "mode": "real", "note": fr.error})
        return

    await _send_broken(websocket, sess, fr.p, fr.q, fr.seconds, engine="cpu")


async def _attack_real_gpu(websocket: WebSocket, sess: Session):
    """Fattorizzazione VERA sulla GPU (CUDA-MPQS), con telemetria in diretta."""
    async def progress(p: dict):
        await websocket.send_json({"type": "attack_progress", **p})

    fr = await ge.factor(sess.bob_key.n, on_progress=progress)
    if not fr.ok:
        await websocket.send_json({
            "type": "attack_done", "success": False, "mode": "real", "engine": "gpu",
            "note": fr.error, "log": fr.log_tail[-6:],
        })
        return
    await _send_broken(websocket, sess, fr.p, fr.q, fr.seconds, engine="gpu")


async def _send_broken(websocket: WebSocket, sess: Session, p: int, q: int,
                       seconds: float, engine: str):
    """Da (p, q): ricostruisce la privata, recupera il segreto, decifra la trascrizione."""
    eve_key = ce.recover_private_key(sess.bob_key.n, sess.bob_key.e, p, q)
    recovered = ce.decapsulate(eve_key, sess.capsule_c)
    plaintext = _decrypt_all(sess, recovered["key"])

    await websocket.send_json({
        "type": "attack_done",
        "success": True,
        "mode": "real",
        "engine": engine,
        "seconds": seconds,
        "p": str(p),
        "q": str(q),
        "secret_ok": recovered["s"] == sess.alice_secret,
        "plaintext": plaintext,
        "frames": len(sess.frames),
    })


async def _attack_virtual(websocket: WebSocket, sess: Session, e: est.Estimate, accelerate: bool):
    """
    Chiave troppo grande per fattorizzarla davvero: mostra la STIMA, in tre fasce.
      * oltre l'orizzonte pratico (~100 anni) -> Eve fallisce (dati illeggibili);
        messaggio ancora più forte se supera l'età dell'universo.
      * entro l'orizzonte pratico -> se 'accelerate', comprime l'attesa e rivela
        cosa Eve otterrebbe (realistico: quelle chiavi SONO state rotte).
    """
    wall_years = e.wall_seconds / est.SECONDS_PER_YEAR

    if e.model == "quantum" and not e.feasible:
        # computer quantistico reale: il limite non è il tempo, sono i qubit
        have, need = e.available_qubits, e.qubits
        note = (f"Questa macchina ha {_it(have)} qubit fisici rumorosi. Per l'algoritmo di "
                f"Shor su RSA-{sess.bits} ne servirebbero circa {_it(need)}, con correzione "
                f"d'errore: {_it(need / have)} volte tanti. Oggi i dati restano illeggibili; "
                f"ma Eve li ha già raccolti e può aspettare.")
        await websocket.send_json({
            "type": "attack_done",
            "success": False,
            "mode": "virtual",
            "note": note,
            "estimate_human": "qubit insufficienti",
            "status": f"Qubit insufficienti: {_it(have)} disponibili, circa {_it(need)} necessari.",
        })
        return

    if wall_years > FEASIBLE_YEARS:
        if e.beyond_universe:
            note = (f"Tempo richiesto: {e.human}. Più dell'età dell'universo: "
                    f"la raccolta di Eve resta illeggibile per sempre.")
        else:
            note = (f"Tempo richiesto: {e.human}, ben oltre l'orizzonte pratico di "
                    f"un attaccante. Con questo hardware i dati restano al sicuro.")
        await websocket.send_json({
            "type": "attack_done",
            "success": False,
            "mode": "virtual",
            "note": note,
            "estimate_human": e.human,
        })
        return

    if not accelerate:
        if e.model == "quantum":
            note = (f"Con un ibrido AI + QC da ~{e.qubits / 1e6:.0f} milioni di qubit fisici "
                    f"basterebbero {e.human}. Una macchina così oggi non esiste: ma Eve "
                    f"ha già raccolto tutto e può aspettare. Premi «Simula (accelerato)» "
                    f"per vedere cosa otterrebbe.")
        else:
            note = (f"Tempo stimato reale: {e.human}. Premi «Simula (accelerato)» "
                    f"per vedere cosa otterrebbe Eve se potesse aspettare.")
        await websocket.send_json({
            "type": "attack_done",
            "success": False,
            "mode": "virtual",
            "note": note,
            "estimate_human": e.human,
            "can_accelerate": True,
        })
        return

    # Simulazione accelerata: una breve animazione lato client; qui riveliamo il
    # risultato perché, dato abbastanza tempo, la fattorizzazione riuscirebbe.
    recovered = ce.decapsulate(sess.bob_key, sess.capsule_c)  # usiamo p,q noti
    plaintext = _decrypt_all(sess, recovered["key"])
    await websocket.send_json({
        "type": "attack_done",
        "success": True,
        "mode": "virtual",
        "simulated": True,
        "estimate_human": e.human,
        "p": str(sess.bob_key.p),
        "q": str(sess.bob_key.q),
        "plaintext": plaintext,
        "frames": len(sess.frames),
    })


def _it(x: float) -> str:
    """Numero leggibile in italiano: 1.121 · 190.476 · 20 milioni."""
    if x >= 1e6:
        v = f"{x / 1e6:.1f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{v} milioni"
    return f"{x:,.0f}".replace(",", ".")


def _decrypt_all(sess: Session, key: bytes) -> str:
    """Decifra l'ultimo pacchetto catturato (= testo completo corrente)."""
    if not sess.frames:
        return ""
    last = sess.frames[-1]
    try:
        return ce.aes_decrypt(key, last.nonce, last.ct)
    except Exception as exc:
        return f"[decifratura fallita: {exc}]"


# monta i file statici (JS/CSS); deve stare dopo le route API
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

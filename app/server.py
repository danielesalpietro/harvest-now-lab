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
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import pathlib

from . import crypto_engine as ce
from . import estimator as est

STATIC_DIR = pathlib.Path(__file__).parent / "static"
REAL_MAX_BITS = est.DEFAULT_REAL_MAX_BITS   # oltre questa soglia -> cronometro virtuale
REAL_TIME_BUDGET_S = 90.0                    # tetto per un attacco "reale"
MAX_FRAMES = 500                             # pacchetti conservati da Eve
FEASIBLE_YEARS = 100.0                       # orizzonte pratico di un attaccante reale

app = FastAPI(title="RSA Hybrid Crypto Demo")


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
    return {"ok": True, "real_max_bits": REAL_MAX_BITS}


@app.get("/api/keysizes")
async def keysizes():
    """Opzioni per la tendina del tipo di chiave."""
    sizes = [
        {"bits": 48,   "label": "RSA-48  (giocattolo · reale)",        "real": True},
        {"bits": 64,   "label": "RSA-64  (giocattolo · reale)",        "real": True},
        {"bits": 96,   "label": "RSA-96  (giocattolo · reale)",        "real": True},
        {"bits": 128,  "label": "RSA-128 (giocattolo · reale, lenta)", "real": True},
        {"bits": 256,  "label": "RSA-256 (debole · stima)",            "real": False},
        {"bits": 512,  "label": "RSA-512 (storica · stima)",           "real": False},
        {"bits": 768,  "label": "RSA-768 (rotta 2009 · stima)",        "real": False},
        {"bits": 896,  "label": "RSA-896 (record 2026 · stima)",       "real": False},
        {"bits": 1024, "label": "RSA-1024 (dismessa · stima)",         "real": False},
        {"bits": 2048, "label": "RSA-2048 (sicura · stima)",           "real": False},
    ]
    return {"sizes": sizes, "hardware": est.HARDWARE_PRESETS}


# --------------------------------------------------------------------------- #
#  WebSocket: handshake + flusso di testo + attacco
# --------------------------------------------------------------------------- #

@app.websocket("/ws")
async def ws(websocket: WebSocket):
    await websocket.accept()
    bits = int(websocket.query_params.get("bits", "48"))
    bits = max(16, min(4096, bits))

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
        "real": sess.bits <= REAL_MAX_BITS,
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
    use_gpu = bool(data.get("use_gpu", False))
    workers = int(data.get("workers", 4))
    accelerate = bool(data.get("accelerate", False))

    e = est.estimate(sess.bits, use_gpu=use_gpu, workers=workers)
    real = sess.bits <= REAL_MAX_BITS

    await websocket.send_json({
        "type": "attack_started",
        "mode": "real" if real else "virtual",
        "bits": sess.bits,
        "estimate": {
            "wall_seconds": e.wall_seconds,
            "human": e.human,
            "core_years": e.total_cpu_core_years,
            "beyond_universe": e.beyond_universe,
            "use_gpu": use_gpu,
            "workers": workers,
            "gpu_equiv": e.gpu_equiv_per_device,
        },
    })

    if real:
        await _attack_real(websocket, sess)
    else:
        await _attack_virtual(websocket, sess, e, accelerate)


async def _attack_real(websocket: WebSocket, sess: Session):
    """Fattorizzazione VERA del modulo, con cronometro reale."""
    try:
        fr = await asyncio.wait_for(
            asyncio.to_thread(ce.factor_modulus, sess.bob_key.n),
            timeout=REAL_TIME_BUDGET_S,
        )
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

    # ricostruisce la privata, recupera il segreto, decifra tutta la trascrizione
    eve_key = ce.recover_private_key(sess.bob_key.n, sess.bob_key.e, fr.p, fr.q)
    recovered = ce.decapsulate(eve_key, sess.capsule_c)
    plaintext = _decrypt_all(sess, recovered["key"])

    await websocket.send_json({
        "type": "attack_done",
        "success": True,
        "mode": "real",
        "seconds": fr.seconds,
        "p": str(fr.p),
        "q": str(fr.q),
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
        await websocket.send_json({
            "type": "attack_done",
            "success": False,
            "mode": "virtual",
            "note": f"Tempo stimato reale: {e.human}. Premi «Simula (accelerato)» "
                    f"per vedere cosa otterrebbe Eve se potesse aspettare.",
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

"""
gpu_engine.py — fattorizzazione REALE su GPU con CUDA-MPQS.

CUDA-MPQS (https://github.com/drjanosch42/cuda-mpqs, LGPL-3.0) è un crivello
quadratico auto-inizializzante (SIQS) che gira interamente su GPU NVIDIA. È lo
strumento giusto per i moduli RSA "bilanciati" (due primi della stessa taglia)
nella fascia che il crivello su CPU in puro Python non può raggiungere.

Questo modulo è opzionale: se il binario o la GPU non ci sono, `detect()`
restituisce None e la demo continua a funzionare solo su CPU.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable, List, Optional

GPU_BIN = os.environ.get("GPU_FACTOR_BIN", "cuda-mpqs")
# fascia di chiavi affidata alla GPU (sotto: basta la CPU; sopra: solo stima)
GPU_MIN_BITS = int(os.environ.get("GPU_MIN_BITS", "129"))
GPU_MAX_BITS = int(os.environ.get("GPU_MAX_BITS", "288"))
# taglie extra proposte nella tendina quando la GPU è disponibile
GPU_DEMO_BITS = [int(b) for b in os.environ.get("GPU_DEMO_BITS", "192,224,288").split(",") if b.strip()]
GPU_TIME_BUDGET_S = float(os.environ.get("GPU_TIME_BUDGET_S", "900"))
# attacchi GPU ammessi tra quello in corso e quelli in attesa
GPU_MAX_QUEUE = int(os.environ.get("GPU_MAX_QUEUE", "4"))
# argomenti extra per il crivello, es. "--lp1_max_witnesses 1M"
GPU_EXTRA_ARGS = os.environ.get("GPU_FACTOR_ARGS", "").split()

_SMI_FIELDS = "utilization.gpu,memory.used,memory.total,temperature.gpu"
_INT_RE = re.compile(r"\d{4,}")
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_EOL_RE = re.compile(r"[\r\n]+")
_STAGE_RE = re.compile(r"\[Stage \d+: (\w+)\]")
_PREFIX_RE = re.compile(r"^(\[[^\]]*\]\s*)+")
_PROGRESS_RE = re.compile(r"Progress: (\d+) / (\d+) .*?Thruput: ([\d.]+) rel/s")
_STAGES = {
    "Tuning": "taratura dei parametri",
    "Sieve": "crivello",
    "Matrix": "costruzione della matrice",
    "LinAlg": "algebra lineare",
    "Sqrt": "radice quadrata",
}

ProgressCb = Callable[[dict], Awaitable[None]]


@dataclass
class GpuInfo:
    name: str
    memory_mb: int
    binary: str


@dataclass
class GpuFactorResult:
    ok: bool
    p: Optional[int] = None
    q: Optional[int] = None
    seconds: float = 0.0
    error: str = ""
    log_tail: List[str] = field(default_factory=list)


_detected: Optional[GpuInfo] = None
_detect_done = False
_gpu_lock: Optional[asyncio.Lock] = None
_queued = 0                     # attacchi GPU in corso o in attesa


class _QueueSlot:
    """Conta gli attacchi in coda sulla GPU, così la coda non cresce senza limite."""

    async def __aenter__(self):
        global _queued
        _queued += 1

    async def __aexit__(self, *exc):
        global _queued
        _queued -= 1


def detect() -> Optional[GpuInfo]:
    """Restituisce la GPU utilizzabile (binario presente + nvidia-smi ok), o None."""
    global _detected, _detect_done
    if _detect_done:
        return _detected
    _detect_done = True

    binary = shutil.which(GPU_BIN)
    if not binary or not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True,
        ).stdout.strip().splitlines()
        name, mem = [x.strip() for x in out[0].split(",")]
        _detected = GpuInfo(name=name, memory_mb=int(mem), binary=binary)
    except Exception:
        _detected = None
    return _detected


def supports(bits: int) -> bool:
    return detect() is not None and GPU_MIN_BITS <= bits <= GPU_MAX_BITS


def _split_factor(n: int, text: str) -> Optional[int]:
    """Cerca nel testo un divisore non banale di n (indipendente dal formato di log)."""
    for tok in _INT_RE.findall(text):
        d = int(tok)
        if 1 < d < n and n % d == 0:
            return d
    return None


async def _telemetry() -> Optional[dict]:
    """Stato istantaneo della GPU: utilizzo, memoria, temperatura."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "nvidia-smi", f"--query-gpu={_SMI_FIELDS}", "--format=csv,noheader,nounits",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=5)
        util, used, total, temp = [x.strip() for x in out.decode().splitlines()[0].split(",")]
        return {"util": _num(util), "mem_used": _num(used), "mem_total": _num(total), "temp": _num(temp)}
    except Exception:
        return None


def _num(s: str) -> Optional[int]:
    try:
        return int(float(s))
    except ValueError:      # "[N/A]" sotto alcune configurazioni WSL
        return None


async def factor(n: int, on_progress: Optional[ProgressCb] = None,
                 timeout: float = GPU_TIME_BUDGET_S) -> GpuFactorResult:
    """
    Fattorizza n sulla GPU. Durante il calcolo invoca `on_progress` circa una
    volta al secondo con tempo trascorso, telemetria GPU, fase in corso e
    avanzamento del crivello (relazioni raccolte / necessarie).
    """
    global _gpu_lock
    info = detect()
    if info is None:
        return GpuFactorResult(ok=False, error="GPU o CUDA-MPQS non disponibili.")
    if _gpu_lock is None:
        _gpu_lock = asyncio.Lock()
    if _queued >= GPU_MAX_QUEUE:
        return GpuFactorResult(ok=False, error="GPU occupata: troppi attacchi in coda, riprova tra poco.")

    async with _QueueSlot(), _gpu_lock:         # un solo crivello alla volta sulla GPU
        workdir = tempfile.mkdtemp(prefix="mpqs_")
        # --verbose: righe di avanzamento del crivello; stdbuf: le riceviamo in diretta
        args = [info.binary, "--N", str(n), "--dir", os.path.join(workdir, "work"),
                "--verbose", *GPU_EXTRA_ARGS]
        if shutil.which("stdbuf"):
            args = ["stdbuf", "-oL", "-eL", *args]
        t0 = time.perf_counter()
        proc = await asyncio.create_subprocess_exec(
            *args, cwd=workdir,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
        )
        tail: List[str] = []
        found: List[int] = []

        stage = [""]
        sieve: dict = {}

        def consume(line: str):
            line = _ANSI_RE.sub("", line).strip()
            if not line:
                return
            m = _STAGE_RE.search(line)
            if m:
                stage[0] = m.group(1)
            m = _PROGRESS_RE.search(line)
            if m:
                rels, target = int(m.group(1)), int(m.group(2))
                sieve.update(rels=rels, target=target, rate=float(m.group(3)),
                             pct=min(100.0, 100.0 * rels / max(1, target)))
                return                          # riga di avanzamento: non serve nel log
            if "[BatchLoop]" in line or "[Buffers]" in line:
                return
            if not found:
                d = _split_factor(n, line)
                if d:
                    found.append(d)
            text = _PREFIX_RE.sub("", line)     # via timestamp e tag [Stage …] [Modulo]
            if text:
                tail.append(text)
                del tail[:-40]

        async def pump():
            # a blocchi, non a righe: le barre di avanzamento usano '\r' senza '\n'
            assert proc.stdout is not None
            buf = ""
            while True:
                chunk = await proc.stdout.read(4096)
                if not chunk:
                    break
                buf += chunk.decode("utf-8", "replace")
                *lines, buf = _EOL_RE.split(buf)
                for line in lines:
                    consume(line)
            consume(buf)

        async def ticker():
            while True:
                await asyncio.sleep(1.0)
                if on_progress:
                    await on_progress({
                        "elapsed": time.perf_counter() - t0,
                        "gpu": await _telemetry(),
                        "stage": _STAGES.get(stage[0], stage[0]),
                        # avanzamento misurabile solo durante il crivello
                        "sieve": dict(sieve) if stage[0] == "Sieve" and sieve else None,
                    })

        pump_task = asyncio.create_task(pump())
        tick_task = asyncio.create_task(ticker())
        waiter = asyncio.create_task(proc.wait())
        timed_out = False
        try:
            done, _ = await asyncio.wait({waiter, tick_task}, timeout=timeout,
                                         return_when=asyncio.FIRST_COMPLETED)
            if tick_task in done:               # il callback è fallito (es. client disconnesso)
                tick_task.result()
            timed_out = waiter not in done
        finally:
            tick_task.cancel()
            if proc.returncode is None:
                proc.kill()
                await proc.wait()
            waiter.cancel()
            try:
                await asyncio.wait_for(pump_task, timeout=5)
            except Exception:
                pump_task.cancel()
            shutil.rmtree(workdir, ignore_errors=True)

        elapsed = time.perf_counter() - t0
        if found:
            p, q = sorted((found[0], n // found[0]))
            return GpuFactorResult(ok=True, p=p, q=q, seconds=elapsed, log_tail=tail)
        if timed_out:
            err = f"Superato il budget di {timeout:.0f}s sulla GPU."
        else:
            err = f"CUDA-MPQS è terminato (codice {proc.returncode}) senza fattori."
        return GpuFactorResult(ok=False, seconds=elapsed, error=err, log_tail=tail)

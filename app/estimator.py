"""
estimator.py — modello di costo del Number Field Sieve (GNFS) e cronometro virtuale.

Obiettivo DIDATTICO, non previsionale: dare un ordine di grandezza credibile del
tempo necessario a fattorizzare una chiave RSA di N bit, ancorato a due fatti
pubblici reali, e tradurlo in una durata leggibile (secondi … secoli … × età
dell'universo).

Ancore usate:
  * RSA-768  ≈ 2000 core-anni di CPU  (fattorizzata nel 2009).
  * RSA-896  ≈ 56 GPU-anni            (~2048 GPU per ~10 giorni, record set. 2026).

La complessità del GNFS è:
      L(N) = exp( (64/9)^(1/3) · (ln N)^(1/3) · (ln ln N)^(2/3) )
Il costo relativo fra due dimensioni è il rapporto dei rispettivi L(N).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

# --- costanti fisiche/di ancoraggio ---------------------------------------- #
_C = (64.0 / 9.0) ** (1.0 / 3.0)         # ≈ 1.9229
_REF_BITS = 768
_REF_CPU_CORE_YEARS = 2000.0             # RSA-768, CPU
_GPU_ANCHOR_BITS = 896
_GPU_ANCHOR_GPU_YEARS = 56.0             # RSA-896, ~2048 GPU × ~10 giorni
SECONDS_PER_YEAR = 365.0 * 24 * 3600
AGE_OF_UNIVERSE_YEARS = 1.38e10

# soglia di default oltre la quale si passa al cronometro VIRTUALE
DEFAULT_REAL_MAX_BITS = 128


def _L(bits: int) -> float:
    """Valore (log) della funzione L del GNFS, in forma logaritmica per stabilità."""
    lnN = bits * math.log(2.0)
    lnlnN = math.log(lnN)
    return _C * (lnN ** (1.0 / 3.0)) * (lnlnN ** (2.0 / 3.0))


def cpu_core_years(bits: int) -> float:
    """Costo stimato in core-anni di CPU, ancorato a RSA-768."""
    # log-differenza per evitare overflow con chiavi grandi
    log_ratio = _L(bits) - _L(_REF_BITS)
    return _REF_CPU_CORE_YEARS * math.exp(log_ratio)


# throughput di una singola GPU espresso in "core-anni di lavoro svolti per anno"
def _gpu_core_years_per_year() -> float:
    anchor_cost = cpu_core_years(_GPU_ANCHOR_BITS)      # core-anni CPU per RSA-896
    return anchor_cost / _GPU_ANCHOR_GPU_YEARS          # equivalenza 1 GPU ↔ N core CPU


_GPU_EQUIV = _gpu_core_years_per_year()                  # ~ quante CPU vale 1 GPU


@dataclass
class Estimate:
    bits: int
    use_gpu: bool
    workers: int
    total_cpu_core_years: float
    throughput_core_years_per_year: float  # lavoro svolto all'anno dall'hardware scelto
    wall_seconds: float
    human: str
    beyond_universe: bool
    gpu_equiv_per_device: float


def estimate(bits: int, use_gpu: bool, workers: int) -> Estimate:
    """
    Stima il tempo di parete per fattorizzare una chiave di 'bits' bit.
      use_gpu=False : 'workers' = numero di core CPU.
      use_gpu=True  : 'workers' = numero di GPU.
    """
    workers = max(1, int(workers))
    total = cpu_core_years(bits)

    if use_gpu:
        throughput = workers * _GPU_EQUIV       # core-anni/anno
    else:
        throughput = float(workers)             # 1 core = 1 core-anno/anno

    wall_years = total / throughput
    wall_seconds = wall_years * SECONDS_PER_YEAR

    return Estimate(
        bits=bits,
        use_gpu=use_gpu,
        workers=workers,
        total_cpu_core_years=total,
        throughput_core_years_per_year=throughput,
        wall_seconds=wall_seconds,
        human=humanize(wall_seconds),
        beyond_universe=wall_years > AGE_OF_UNIVERSE_YEARS,
        gpu_equiv_per_device=_GPU_EQUIV,
    )


# --------------------------------------------------------------------------- #
#  Durate leggibili
# --------------------------------------------------------------------------- #

_UNITS = [
    ("secondi", 1.0),
    ("minuti", 60.0),
    ("ore", 3600.0),
    ("giorni", 86400.0),
    ("anni", SECONDS_PER_YEAR),
    ("secoli", SECONDS_PER_YEAR * 100),
    ("millenni", SECONDS_PER_YEAR * 1000),
]


def humanize(seconds: float) -> str:
    """Traduce una durata in secondi nella forma più parlante."""
    if seconds < 1e-3:
        return f"{seconds * 1e6:.0f} µs"
    if seconds < 1.0:
        return f"{seconds * 1e3:.0f} ms"

    years = seconds / SECONDS_PER_YEAR
    if years > AGE_OF_UNIVERSE_YEARS:
        factor = years / AGE_OF_UNIVERSE_YEARS
        return f"≈ {_sci(factor)} volte l'età dell'universo"

    # scegli l'unità più grande con valore >= 1
    chosen_name, chosen_div = _UNITS[0]
    for name, div in _UNITS:
        if seconds >= div:
            chosen_name, chosen_div = name, div
        else:
            break
    value = seconds / chosen_div
    if value >= 1000:
        return f"{_sci(value)} {chosen_name}"
    if value >= 100:
        return f"{value:.0f} {chosen_name}"
    if value >= 10:
        return f"{value:.1f} {chosen_name}"
    return f"{value:.2f} {chosen_name}"


def _sci(x: float) -> str:
    """Notazione compatta: 12.3, 4.5 mila, 6.7 milioni, oppure 1.2×10^15."""
    if x < 1e3:
        return f"{x:.1f}"
    if x < 1e6:
        return f"{x/1e3:.1f} mila"
    if x < 1e9:
        return f"{x/1e6:.1f} milioni"
    if x < 1e12:
        return f"{x/1e9:.1f} miliardi"
    exp = int(math.floor(math.log10(x)))
    mant = x / (10 ** exp)
    return f"{mant:.1f}×10^{exp}"


# presets di "macchina" per la tendina dell'hardware
HARDWARE_PRESETS = {
    "laptop-4core":      {"label": "Laptop (4 core CPU)",            "use_gpu": False, "workers": 4},
    "workstation-16core":{"label": "Workstation (16 core CPU)",      "use_gpu": False, "workers": 16},
    "server-128core":    {"label": "Server (128 core CPU)",          "use_gpu": False, "workers": 128},
    "gpu-1":             {"label": "1× GPU (RTX PRO 4000)",          "use_gpu": True,  "workers": 1},
    "gpu-8":             {"label": "8× GPU (nodo singolo)",          "use_gpu": True,  "workers": 8},
    "gpu-2048":          {"label": "2048× GPU (scenario RSA-896)",   "use_gpu": True,  "workers": 2048},
}


if __name__ == "__main__":
    print("== Autotest estimator ==")
    print(f"1 GPU equivale a ~{_GPU_EQUIV:,.0f} core CPU (ancoraggio RSA-896)\n")
    print(f"{'bit':>6} {'core-anni CPU':>16} {'1 laptop(4c)':>22} {'2048 GPU':>22}")
    for bits in [48, 128, 256, 512, 768, 896, 1024, 2048]:
        cy = cpu_core_years(bits)
        e_lap = estimate(bits, use_gpu=False, workers=4)
        e_gpu = estimate(bits, use_gpu=True, workers=2048)
        print(f"{bits:>6} {cy:>16.3g} {e_lap.human:>22} {e_gpu.human:>22}")
    print()
    # Controllo di coerenza con le ancore reali:
    rsa768 = estimate(768, use_gpu=False, workers=1)
    rsa896 = estimate(896, use_gpu=True, workers=2048)
    print(f"[check] RSA-768 su 1 core  -> {rsa768.human}  (atteso ~2000 anni)")
    print(f"[check] RSA-896 su 2048 GPU-> {rsa896.human}  (atteso ~10 giorni)")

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


# --- modello quantistico (ipotetico, solo didattico) ------------------------ #
# Ancora: Gidney & Ekerå, "How to factor 2048 bit RSA integers in 8 hours using
# 20 million noisy qubits" (Quantum 5, 433, 2021). Algoritmo di Shor con
# correzione d'errore a codice di superficie. NESSUNA macchina simile esiste oggi.
# La profondità di misura del loro circuito cresce come 500·n² + n²·lg n: la
# usiamo per scalare il tempo; i qubit fisici li scaliamo linearmente in n.
_Q_REF_BITS = 2048
_Q_REF_SECONDS = 8.0 * 3600
_Q_REF_PHYSICAL_QUBITS = 20e6


def _q_depth(bits: int) -> float:
    n = float(bits)
    return 500.0 * n * n + n * n * math.log2(n)


def quantum_seconds(bits: int) -> float:
    return _Q_REF_SECONDS * _q_depth(bits) / _q_depth(_Q_REF_BITS)


def quantum_physical_qubits(bits: int) -> float:
    return _Q_REF_PHYSICAL_QUBITS * bits / _Q_REF_BITS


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
    model: str = "gnfs"                    # "gnfs" (classico) | "quantum" (Shor)
    qubits: float = 0.0                    # qubit fisici richiesti (solo modello quantistico)
    available_qubits: float = 0.0          # qubit della macchina scelta (0 = ipotetica, bastano)
    feasible: bool = True                  # False: la macchina quantistica non ha abbastanza qubit


def estimate(bits: int, use_gpu: bool, workers: int, model: str = "gnfs",
             available_qubits: float = 0.0) -> Estimate:
    """
    Stima il tempo di parete per fattorizzare una chiave di 'bits' bit.
      use_gpu=False : 'workers' = numero di core CPU.
      use_gpu=True  : 'workers' = numero di GPU.
      model="quantum": algoritmo di Shor; 'workers' è ignorato. Con
          'available_qubits' > 0 (macchina reale) l'attacco è fattibile solo se
          i qubit bastano; con 0 la macchina è ipotetica e li ha tutti.
    """
    workers = max(1, int(workers))
    total = cpu_core_years(bits)

    if model == "quantum":
        wall_seconds = quantum_seconds(bits)
        needed = quantum_physical_qubits(bits)
        return Estimate(
            bits=bits, use_gpu=False, workers=1,
            total_cpu_core_years=total,
            throughput_core_years_per_year=0.0,
            wall_seconds=wall_seconds,
            human=humanize(wall_seconds),
            beyond_universe=False,
            gpu_equiv_per_device=_GPU_EQUIV,
            model="quantum",
            qubits=needed,
            available_qubits=float(available_qubits),
            feasible=available_qubits <= 0 or available_qubits >= needed,
        )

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


# --------------------------------------------------------------------------- #
#  Catalogo dell'hardware simulato (tendina "Hardware dell'attaccante")
# --------------------------------------------------------------------------- #
# SEMPLIFICAZIONE DICHIARATA: i modelli si distinguono solo per NUMERO DI UNITÀ.
#   * CPU e supercomputer: ogni core vale 1 core dell'ancora RSA-768
#     (qualunque marca o anno; per i supercomputer i core totali della TOP500);
#   * GPU: ogni scheda vale 1 GPU dell'ancora RSA-896 (qualunque modello);
#   * QC : conta il numero di qubit fisici dichiarato dal costruttore.
# Non esistono misure pubbliche di fattorizzazione per ogni modello, quindi non
# inventiamo velocità relative. 'count' è il numero di unità proposto di default.
_NON_CUDA = ("I crivelli GPU pubblici sono scritti per CUDA (NVIDIA): per questo "
             "acceleratore l'equivalenza con una GPU è puramente ipotetica.")
_HPC = "Supercomputer (TOP500, nov. 2026)"
_HPC_NOTE = ("Core totali dichiarati nella classifica TOP500 di novembre 2026, acceleratori "
             "compresi; qui ogni core vale un core CPU dell'ancora.")

HARDWARE_PRESETS = {
    # --- generici --------------------------------------------------------- #
    "laptop-4core":     {"group": "Generici", "kind": "cpu", "label": "Laptop (4 core)", "cores": 4, "count": 1},
    "gpu-2048":         {"group": "Generici", "kind": "gpu", "label": "GPU da data center (scenario RSA-896)",
                         "count": 2048},
    # --- CPU -------------------------------------------------------------- #
    "intel-i9-14900k":  {"group": "CPU", "kind": "cpu", "label": "Intel Core i9-14900K (24 core)", "cores": 24, "count": 1},
    "intel-xeon-6980p": {"group": "CPU", "kind": "cpu", "label": "Intel Xeon 6980P (128 core)", "cores": 128, "count": 1},
    "amd-ryzen-9950x":  {"group": "CPU", "kind": "cpu", "label": "AMD Ryzen 9 9950X (16 core)", "cores": 16, "count": 1},
    "amd-epyc-9965":    {"group": "CPU", "kind": "cpu", "label": "AMD EPYC 9965 (192 core)", "cores": 192, "count": 1},
    "apple-m4-max":     {"group": "CPU", "kind": "cpu", "label": "Apple M4 Max (16 core)", "cores": 16, "count": 1},
    "ampere-one-192":   {"group": "CPU", "kind": "cpu", "label": "AmpereOne A192-32X (192 core)", "cores": 192, "count": 1},
    # --- supercomputer: core totali dalla classifica TOP500 di novembre 2026 - #
    # (https://top500.org/lists/top500/list/2026/11/). Il valore "Cores" della
    # classifica comprende gli acceleratori; qui ogni core vale un core CPU.
    "hpc-lineshine":    {"group": _HPC, "kind": "hpc", "label": "#1 LineShine · Cina (13.789.440 core)",
                         "cores": 13_789_440, "count": 1, "note": _HPC_NOTE},
    "hpc-el-capitan":   {"group": _HPC, "kind": "hpc", "label": "#2 El Capitan · USA (11.340.000 core)",
                         "cores": 11_340_000, "count": 1, "note": _HPC_NOTE},
    "hpc-frontier":     {"group": _HPC, "kind": "hpc", "label": "#3 Frontier · USA (9.066.176 core)",
                         "cores": 9_066_176, "count": 1, "note": _HPC_NOTE},
    "hpc-aurora":       {"group": _HPC, "kind": "hpc", "label": "#4 Aurora · USA (9.264.128 core)",
                         "cores": 9_264_128, "count": 1, "note": _HPC_NOTE},
    "hpc-jupiter":      {"group": _HPC, "kind": "hpc", "label": "#5 JUPITER Booster · Germania (4.801.344 core)",
                         "cores": 4_801_344, "count": 1, "note": _HPC_NOTE},
    "hpc-eni-hpc7":     {"group": _HPC, "kind": "hpc", "label": "#6 HPC7 · Eni, Italia (3.461.472 core)",
                         "cores": 3_461_472, "count": 1, "note": _HPC_NOTE},
    "hpc-eagle":        {"group": _HPC, "kind": "hpc", "label": "#7 Eagle · Microsoft Azure, USA (2.073.600 core)",
                         "cores": 2_073_600, "count": 1, "note": _HPC_NOTE},
    "hpc-eni-hpc6":     {"group": _HPC, "kind": "hpc", "label": "#8 HPC6 · Eni, Italia (3.143.520 core)",
                         "cores": 3_143_520, "count": 1, "note": _HPC_NOTE},
    "hpc-fugaku":       {"group": _HPC, "kind": "hpc", "label": "#9 Fugaku · Giappone (7.630.848 core)",
                         "cores": 7_630_848, "count": 1, "note": _HPC_NOTE},
    "hpc-alps":         {"group": _HPC, "kind": "hpc", "label": "#10 Alps · Svizzera (2.121.600 core)",
                         "cores": 2_121_600, "count": 1, "note": _HPC_NOTE},
    "hpc-leonardo":     {"group": _HPC, "kind": "hpc", "label": "#13 Leonardo · CINECA, Italia (1.824.768 core)",
                         "cores": 1_824_768, "count": 1, "note": _HPC_NOTE},
    "hpc-marenostrum5": {"group": _HPC, "kind": "hpc", "label": "#18 MareNostrum 5 ACC · Spagna (663.040 core)",
                         "cores": 663_040, "count": 1, "note": _HPC_NOTE},
    "hpc-lisa":         {"group": _HPC, "kind": "hpc", "label": "#49 LISA · CINECA, Italia (191.232 core)",
                         "cores": 191_232, "count": 1, "note": _HPC_NOTE},
    # --- GPU e acceleratori ------------------------------------------------ #
    "nvidia-rtx-4090":  {"group": "GPU e acceleratori", "kind": "gpu", "label": "NVIDIA RTX 4090", "count": 1},
    "nvidia-h100":      {"group": "GPU e acceleratori", "kind": "gpu", "label": "NVIDIA H100", "count": 8},
    "amd-rx-7900xtx":   {"group": "GPU e acceleratori", "kind": "gpu", "label": "AMD Radeon RX 7900 XTX", "count": 1,
                         "note": _NON_CUDA},
    "amd-mi300x":       {"group": "GPU e acceleratori", "kind": "gpu", "label": "AMD Instinct MI300X", "count": 8,
                         "note": _NON_CUDA},
    "intel-gaudi3":     {"group": "GPU e acceleratori", "kind": "gpu", "label": "Intel Gaudi 3", "count": 8,
                         "note": "Gaudi 3 è un acceleratore per l'AI, non una GPU generica. " + _NON_CUDA},
    # --- computer quantistici reali (qubit fisici dichiarati) -------------- #
    "qc-iqm-radiance":  {"group": "Computer quantistici (reali)", "kind": "qc",
                         "label": "IQM Radiance 54 · CINECA (54 qubit)", "qubits": 54},
    "qc-quantinuum":    {"group": "Computer quantistici (reali)", "kind": "qc",
                         "label": "Quantinuum Helios (98 qubit)", "qubits": 98},
    "qc-google-willow": {"group": "Computer quantistici (reali)", "kind": "qc",
                         "label": "Google Willow (105 qubit)", "qubits": 105},
    "qc-pasqal-140":    {"group": "Computer quantistici (reali)", "kind": "qc",
                         "label": "Pasqal · atomi neutri (140 qubit)", "qubits": 140},
    "qc-ibm-heron":     {"group": "Computer quantistici (reali)", "kind": "qc",
                         "label": "IBM Heron r2 (156 qubit)", "qubits": 156},
    "qc-ibm-condor":    {"group": "Computer quantistici (reali)", "kind": "qc",
                         "label": "IBM Condor (1.121 qubit)", "qubits": 1121},
    # --- ipotetico --------------------------------------------------------- #
    "ai-qc":            {"group": "Ipotetico", "kind": "qc",
                         "label": "Ibrido AI + QC (ipotetico · Shor)", "qubits": 0},
}
DEFAULT_PRESET = "laptop-4core"


def resolve_hardware(key, count=None) -> dict:
    """Traduce (preset, numero di unità) nei parametri di `estimate`."""
    preset = HARDWARE_PRESETS.get(str(key), HARDWARE_PRESETS[DEFAULT_PRESET])
    try:
        count = int(count) if count is not None else int(preset.get("count", 1))
    except (TypeError, ValueError):
        count = int(preset.get("count", 1))
    count = max(1, min(count, 10_000_000))
    kind = preset["kind"]
    if kind == "qc":
        count = 1                                   # i QC non si sommano
    return {
        "label": preset["label"],
        "kind": kind,
        "count": count,
        "use_gpu": kind == "gpu",
        "workers": count * preset.get("cores", 1) if kind in ("cpu", "hpc") else count,
        "model": "quantum" if kind == "qc" else "gnfs",
        "qubits": float(preset.get("qubits", 0)),
        "note": preset.get("note", ""),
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
    print()
    print("Ibrido AI + QC ipotetico (Shor, ancora Gidney-Ekerå):")
    for bits in [512, 1024, 2048, 4096]:
        q = estimate(bits, use_gpu=False, workers=1, model="quantum")
        print(f"{bits:>6} {q.human:>16}  ~{q.qubits / 1e6:.0f} milioni di qubit fisici")
    print()
    print("Catalogo su RSA-2048:")
    for key in HARDWARE_PRESETS:
        hw = resolve_hardware(key)
        e = estimate(2048, hw["use_gpu"], hw["workers"], hw["model"], hw["qubits"])
        esito = e.human if e.feasible else f"non fattibile: {hw['qubits']:.0f} qubit su ~{e.qubits / 1e6:.0f} milioni"
        print(f"  {hw['count']:>5}× {hw['label']:<42} {esito}")

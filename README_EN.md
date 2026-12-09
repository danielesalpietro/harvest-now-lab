# RSA Hybrid Crypto Lab 🔐

🇮🇹 [Versione italiana](README.md) · 🌐 [Landing page](https://danielesalpietro.github.io/harvest-now-lab/en/)

An educational demo in a Docker container: two systems (**Alice** and **Bob**)
talk over **real hybrid encryption** (RSA for the key exchange + AES-256-GCM for
the data), while **Eve** intercepts everything on the wire and tries to break
RSA *offline* by factoring the modulus.

It makes the underlying ideas tangible: why breaking RSA does not automatically
decrypt the data, why key size is everything, and why RSA-896 fell in 2026 while
RSA-2048 did not.

> The web interface is in Italian. This file translates the documentation and
> quotes interface labels in their original form.

---

## Getting started

```bash
docker compose up --build
```

Then open **http://localhost:8000**

(or without compose: `docker build -t rsa-lab . && docker run -p 8000:8000 rsa-lab`)

### GPU variant (NVIDIA)

With an NVIDIA GPU, Eve can **really** factor keys beyond 128 bits using
[CUDA-MPQS](https://github.com/drjanosch42/cuda-mpqs), a quadratic sieve that
runs entirely on the card:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

You need NVIDIA drivers on the host and GPU support in Docker (Docker Desktop
with WSL2 on Windows, NVIDIA Container Toolkit on Linux). The first build
downloads the `nvidia/cuda` image (~4 GB) and compiles the sieve. For cards
other than the RTX 20xx series, change `GPU_TARGET` in `docker-compose.gpu.yml`.

Without a GPU the demo still works: only CPU factoring remains.

Timings measured on an **RTX 2060 (6 GB)**, one key per size:

| Key | Real time | Notes |
|-----|-----------|-------|
| RSA-160 | ~1 s | |
| RSA-192 | ~4 s | |
| RSA-224 | ~4 s | |
| RSA-256 | ~20 s | |
| RSA-288 | ~3 min | default cap for the real attack |
| RSA-320 | — | GPU out of memory with auto-selected parameters |

Useful environment variables (service `rsa-lab`):

| Variable | Default | Meaning |
|----------|---------|---------|
| `GPU_MAX_BITS` | `288` | largest key size really attacked on the GPU |
| `GPU_DEMO_BITS` | `192,224,288` | extra sizes added to the key list |
| `GPU_TIME_BUDGET_S` | `900` | maximum time for one attack |
| `GPU_FACTOR_ARGS` | *(empty)* | extra arguments for `cuda-mpqs` |

### Ready-made images

On every release the images are published to GitHub Container Registry by the
`.github/workflows/publish-images.yml` workflow, so there is nothing to build:

```bash
# CPU only
docker run -p 8000:8000 ghcr.io/danielesalpietro/harvest-now-lab:latest

# with an NVIDIA GPU
docker run --gpus all -p 8000:8000 ghcr.io/danielesalpietro/harvest-now-lab:gpu
```

| Tag | Contents |
|-----|----------|
| `latest`, `1.0.0`, `1.0` | CPU only |
| `gpu`, `1.0.0-gpu`, `1.0-gpu` | NVIDIA + CUDA-MPQS |

The GPU image is built with CUDA 12.6 for several architectures: Turing (RTX
20xx), Ampere (RTX 30xx, A100), Ada (RTX 40xx) and Hopper (H100). RTX 50xx
cards are not covered, because they need a newer CUDA release. **It has only
been tested on an RTX 2060**: it should work on the other cards, but that is
not verified. With more video memory you can raise `GPU_MAX_BITS` beyond 288,
which is also untested. The CPU-side code is built for the `x86-64-v2` level
(SSE4.2), so the image also runs on older processors without AVX2.

### RunPod

To run the demo on a GPU pod, create a template with these values:

| Field | Value |
|-------|-------|
| Container Image | `ghcr.io/danielesalpietro/harvest-now-lab:gpu` |
| Container Disk | 5 GB |
| Volume | none: the demo stores no data |
| Expose HTTP Ports | `8000` |
| Start Command | empty: the image already starts the server |

The demo answers at `https://[POD_ID]-8000.proxy.runpod.net` [19]. Three caveats:

- **Package visibility.** On first publish GitHub may create the package as
  private even if the repository is public [20]. Make it public in the package
  settings, otherwise RunPod asks for registry credentials.
- **WebSocket.** The demo uses a WebSocket, and RunPod's HTTP proxy goes
  through Cloudflare with a 100-second limit; the documentation does not
  guarantee that WebSockets work there. If the page shows «Errore di
  connessione WebSocket», move port 8000 to *Expose TCP Ports* and use the IP
  address and external port RunPod assigns.
- **Not tested on RunPod.** These instructions follow the documentation, not a direct test.

### Exposing the demo on a network

The demo has **no authentication**: anyone who knows the address can use it,
GPU included. It therefore has limits, adjustable through environment variables:

| Variable | Default | Meaning |
|----------|---------|---------|
| `MAX_SESSIONS` | `64` | concurrent connections; the rest are refused |
| `CPU_ATTACK_SLOTS` | `2` | concurrent CPU factorizations |
| `GPU_MAX_QUEUE` | `4` | GPU attacks allowed between the running one and those waiting |
| `MAX_TEXT_CHARS` | `4000` | maximum length of Alice's message |

The limits contain abuse; they do not prevent it. On a pay-per-use service such
as RunPod the pod costs money while it is on: stop it when the demo is not needed.

---

## How to use it

1. **Key type** («Tipo di chiave»): from toy RSA-48 up to RSA-2048.
   - ≤ 128 bits → Eve **really** factors on the CPU, with a **real** stopwatch.
   - up to 288 bits, GPU variant only → Eve **really** factors on the card, with
     live utilisation, memory, temperature and sieve progress.
   - beyond that → an **estimated** attack with a **virtual** stopwatch.
2. **Attacker hardware** («Hardware dell'attaccante»): depends on the key.
   - Real attacks: the machine running the demo, for example
     «1× RTX 2060 (CUDA-MPQS)» or «CPU · questa macchina (SymPy)».
   - Estimates: pick a system from the [simulated catalog](#the-simulated-systems)
     (CPUs, TOP500 supercomputers, GPUs and accelerators, real quantum
     computers, a hypothetical AI + QC hybrid) and, for classical systems, the
     **number of units**.
3. Press **① Genera chiavi & connetti** → Bob publishes the key, Alice
   encapsulates the secret, the handshake starts.
4. Type in **Alice**'s box: the text travels encrypted in real time, shows up
   decrypted at **Bob**, and scrolls by as unreadable ciphertext at **Eve**.
5. Press **② Attacca (Eve)**:
   - small key → she really breaks it and shows `p`, `q`, the real time and the
     decrypted message;
   - large key, classical hardware → you get the **estimated time** (seconds …
     centuries … × the age of the universe). If it is within a plausible horizon,
     **⏩ Simula (accelerato)** compresses the wait and reveals what Eve would
     get; otherwise the data stays unreadable;
   - large key, real quantum computer → the attack fails and shows the **qubit
     gap**: how many the machine has and how many it would need.

### Try these combinations
| Key | Hardware | Result |
|-----|----------|--------|
| RSA-64 | this machine's CPU | broken in milliseconds, real |
| RSA-256 | 1× RTX 2060 (CUDA-MPQS) | broken in ~20 s, real (GPU variant) |
| RSA-896 | 1× Laptop (4 cores) | ~20 millennia → safe |
| RSA-896 | 2048× data-center GPU | **~10 days** → falls (like the real 2026 record) |
| RSA-1024 | 2048× data-center GPU | ~300 days → falls (at a high price) |
| RSA-1024 | 4× AMD EPYC 9965 (768 cores) | ~3 millennia → safe |
| RSA-1024 | 1× LineShine, TOP500 number one | ~65 days → falls |
| RSA-1024 | 1× Leonardo (CINECA) | ~1.3 years → falls, with a lot of patience |
| RSA-2048 | 2048× data-center GPU | ~10⁶ millennia → out of reach |
| RSA-2048 | 1× Laptop (4 cores) | ≈ 51,500× the age of the universe |
| RSA-2048 | IBM Condor (1,121 qubits) | not enough qubits: ~20 million needed |
| RSA-2048 | AI + QC hybrid (hypothetical) | **~8 hours** with ~20 million qubits → falls, but the machine does not exist |

---

## The cryptographic scheme

```
Bob:   generates (n=p·q, e, d)  and publishes (n, e)
Alice: picks a random s  →  c = s^e mod n     (RSA encapsulation)
       K = SHA-256(s)                         (AES-256 session key)
       text → AES-256-GCM(K)                  (the data channel)
Eve:   records c and every AES packet. To read them she must:
       factor n → p,q → d → s = c^d mod n → K → decrypt
```

> **Teaching note.** Encapsulation uses "textbook" RSA (no OAEP) so that it
> works at any size, toy ones included; production systems use RSA-OAEP or a
> KEM. The heart of the demo is the *factorization*.

## The time estimates

The model is based on the complexity of the **General Number Field Sieve**
`L(N)=exp((64/9)^⅓·(ln N)^⅓·(ln ln N)^⅔)` [2], anchored to two real facts:

- **RSA-768** ≈ 2000 CPU core-years (factored in 2009) [3];
- **RSA-896** ≈ 56 GPU-years, i.e. ~2048 GPUs for ~10 days (record of September 2026) [4].

These are **orders of magnitude for illustration**, not exact predictions. One
GPU is estimated as equivalent to ~1450 CPU cores for this kind of computation
(derived from the RSA-896 anchor).

> **Note on the RSA-896 anchor.** The 56 GPU-years are the product 2048 GPUs ×
> 10 days, which is an upper bound: the secondary sources consulted speak of *up
> to* 2048 GPUs and about 30 GPU-years in total [4]. With 30 GPU-years the GPU
> estimates would drop by roughly half; the orders of magnitude do not change.

---

## The simulated systems

The «Hardware dell'attaccante» catalog is used for **estimates** only: the demo
never actually runs on any of these systems. It is defined in
`app/estimator.py` (`HARDWARE_PRESETS`).

**The model's single rule: only the number of units counts.**

- **CPUs**: every core counts as one core of the RSA-768 anchor, whatever the
  brand, architecture or year. Performance and efficiency cores count the same.
- **Supercomputers**: the total cores stated in the TOP500 list count, all
  treated as CPU cores.
- **GPUs and accelerators**: every card counts as one GPU of the RSA-896 anchor,
  whatever the model.
- **Quantum computers**: the number of physical qubits stated by the
  manufacturer counts.

There are no public factoring measurements for each model, so the demo **does
not invent relative speeds** between brands. The consequences are stated
openly: estimates for modern CPUs are pessimistic (a 2025 core is faster than a
2009 one), and two very different GPUs give the same time. The specifications
below are informative and do not enter the calculation, except cores and qubits.

### CPUs

| Model | Vendor | Cores | Notes |
|-------|--------|-------|-------|
| Generic laptop | — | 4 | "any machine" reference |
| Core i9-14900K | Intel | 24 | 8 P-cores + 16 E-cores, 32 threads |
| Xeon 6980P | Intel | 128 | 256 threads, server |
| Ryzen 9 9950X | AMD | 16 | Zen 5, desktop |
| EPYC 9965 | AMD | 192 | 384 threads, Zen 5c, server [15] |
| M4 Max | Apple | 16 | 12 P-cores + 4 E-cores, ARM |
| AmpereOne A192-32X | Ampere | 192 | ARM, server [15] |

### Supercomputers (TOP500, November 2026)

The top ten of the November 2026 TOP500 list [18], plus three European systems
of interest: Leonardo and LISA at CINECA and MareNostrum 5 in Barcelona. Cores
and performance are as printed in the list; the last column is the demo's
estimate, not a measured figure.

| Rank | System | Site | Country | Cores | Rmax (PFlop/s) | Processors and accelerators | RSA-1024 in the model |
|------|--------|------|---------|-------|----------------|-----------------------------|-----------------------|
| 1 | LineShine | NSCS Shenzhen | China | 13,789,440 | 2,198.40 | LX2 304C, LingQi | ~65 days |
| 2 | El Capitan | DOE/NNSA/LLNL | USA | 11,340,000 | 1,809.00 | AMD EPYC 24C, AMD Instinct MI300A | ~79 days |
| 3 | Frontier | DOE/SC/Oak Ridge | USA | 9,066,176 | 1,353.00 | AMD EPYC 64C, AMD Instinct MI250X | ~98 days |
| 4 | Aurora | DOE/SC/Argonne | USA | 9,264,128 | 1,012.00 | Xeon CPU Max 9470, Intel Data Center GPU Max | ~96 days |
| 5 | JUPITER Booster | EuroHPC/FZJ | Germany | 4,801,344 | 1,000.00 | NVIDIA GH200 Superchip | ~186 days |
| 6 | HPC7 | Eni | Italy | 3,461,472 | 571.50 | AMD EPYC 24C, AMD Instinct MI300A | ~258 days |
| 7 | Eagle | Microsoft Azure | USA | 2,073,600 | 561.20 | Xeon Platinum 8480C, NVIDIA H100 | ~1.2 years |
| 8 | HPC6 | Eni | Italy | 3,143,520 | 477.90 | AMD EPYC 64C, AMD Instinct MI250X | ~284 days |
| 9 | Fugaku | RIKEN R-CCS | Japan | 7,630,848 | 442.01 | Fujitsu A64FX 48C (no accelerators) | ~117 days |
| 10 | Alps | CSCS | Switzerland | 2,121,600 | 434.90 | NVIDIA Grace 72C, NVIDIA GH200 Superchip | ~1.2 years |
| 13 | Leonardo | EuroHPC/CINECA | Italy | 1,824,768 | 241.20 | Xeon Platinum 8358, NVIDIA A100 | ~1.3 years |
| 18 | MareNostrum 5 ACC | EuroHPC/BSC | Spain | 663,040 | 175.30 | Xeon Platinum 8460Y+, NVIDIA H100 | ~3.7 years |
| 49 | LISA | EuroHPC/CINECA | Italy | 191,232 | 56.88 | Xeon Platinum 8558, NVIDIA H100 | ~12.8 years |

Two caveats about the model:

- the TOP500 "Cores" figure **includes accelerator cores**, and the demo treats
  them all as anchor CPU cores. For GPU-based systems this understates the
  power the model itself would assign to the cards, so the estimates are
  conservative;
- a supercomputer is never dedicated to a single computation for months: the
  time shown assumes exclusive use of the whole machine.

Google and IBM do not appear in the top 100 of the list, either as site or as
manufacturer; Microsoft is there with Eagle and with three more Azure systems
beyond rank fifty.

### GPUs and accelerators

| Model | Vendor | Memory | Default units | Notes |
|-------|--------|--------|---------------|-------|
| Data-center GPU | — | — | 2048 | the RSA-896 record scenario [4] |
| RTX 4090 | NVIDIA | 24 GB | 1 | CUDA |
| H100 | NVIDIA | 80 GB HBM3 | 8 | CUDA, data center |
| Radeon RX 7900 XTX | AMD | 24 GB GDDR6 | 1 | not CUDA |
| Instinct MI300X | AMD | 192 GB HBM3 | 8 | not CUDA [16] |
| Gaudi 3 | Intel | 128 GB HBM2e | 8 | AI accelerator, not CUDA [17] |

Public GPU sieves, including the one this demo uses [5], are written for
**CUDA**, that is, for NVIDIA cards. For AMD and Intel accelerators the
equivalence "one card = one anchor GPU" is purely hypothetical, and the demo
says so when the attack starts. Gaudi 3 is also designed for AI workloads, not
for general-purpose integer computation.

### Real quantum computers

| System | Technology | Physical qubits | Stated figures | Status | Source |
|--------|------------|-----------------|----------------|--------|--------|
| IQM Radiance 54 ("NOX" QPU) | superconducting | 54 | integrated with the Leonardo supercomputer | operational at CINECA, Bologna; inaugurated June 2026 | [9] |
| Quantinuum Helios | trapped ions ¹³⁷Ba⁺, QCCD architecture | 98 | gate fidelity 99.9975% (1 qubit) and 99.921% (2 qubits), all-to-all connectivity | announced November 2025 | [10] |
| Google Willow | superconducting | 105 | mean CZ gate error 0.33%, mean T1 98 µs | announced December 2024 | [11] |
| Pasqal | neutral atoms | 140 | system delivered in Italy for integration with Leonardo | delivered in 2026 | [12] |
| IBM Heron r2 | superconducting (fixed-frequency transmons) | 156 | — | in service | [13] |
| IBM Condor | superconducting | 1,121 | scaling demonstrator, not a production system | unveiled December 2023 | [13] |

A "—" in the "Stated figures" column means no verifiable figure was found in
the sources consulted. Qubit counts are the **physical, noisy** qubits stated by
the manufacturers, checked against the sources on 7 December 2026.

**Why the attack fails.** Shor's algorithm [6] needs *logical* qubits, protected
by error correction; each logical qubit costs thousands of physical ones. The
reference estimate [7] assumes a 0.1% gate error rate, a 1 µs surface-code cycle
time, a 10 µs reaction time and a planar grid with nearest-neighbour
connectivity. On that basis:

| Key | Physical qubits needed (model) | Time (model) | Gap versus IBM Condor (1,121) |
|-----|--------------------------------|--------------|-------------------------------|
| RSA-512 | ~5 million | ~30 minutes | ~4,500× |
| RSA-1024 | ~10 million | ~2 hours | ~8,900× |
| RSA-2048 | ~20 million | ~8 hours | ~17,800× |
| RSA-4096 | ~40 million | ~1.3 days | ~35,700× |

The qubit count understates the real gap: today's machines do not yet have
error correction at this scale. That is why, faced with a real quantum
computer, the demo shows the missing qubits instead of a time.

### The «Ibrido AI + QC» preset (hypothetical)

This is the *harvest now, decrypt later* scenario: Eve records today and
decrypts once a large enough quantum computer exists. The preset **does not
describe a real machine**. It uses Shor's algorithm [6] with the estimate by
Gidney and Ekerå [7]:

- time scaled with the measurement depth of their circuit, `500·n² + n²·lg n`,
  anchored at 8 hours for `n = 2048`;
- physical qubits scaled linearly, anchored at 20 million for `n = 2048`.

Both scalings are teaching simplifications: the paper gives point estimates,
not a law valid at every size.

In the hybrid system the quantum computer finds the period, while the classical
side (the "AI" here) decodes errors in real time and optimises the circuits. The
AI's contribution is **not quantified** in the model. A more recent estimate [8]
goes below one million qubits at the price of about a week of computation, under
the same physical assumptions: the order of magnitude remains far from today's
machines.

---

## Beyond quantum: P-256 and AI-assisted cryptanalysis

The demo stages only one way for Eve's recordings to become readable: a large
enough quantum computer. In early December 2026 a second way came to light, one
that **needs no quantum hardware**: a mathematical discovery that weakens the
algorithm itself.

### What happened (3–5 December 2026)

- **Anthropic and OpenAI**, in a joint statement [21], say they each found,
  while testing unreleased models, weaknesses in the **mathematics** of
  cryptosystems in use, not in their implementations. The findings do not
  affect NIST's post-quantum standards. Both companies moved the PQC migration
  of their own systems to the first half of 2027.
- **The affected algorithms have not been disclosed.** The signs point to
  **ECDSA/ECDH on the P-256 curve**. Bruce Schneier reports hearing from a
  reliable source that P-256 has been broken, without knowing the details [22].
  Mozilla believes at least one widely deployed asymmetric cryptosystem could
  now be within reach of well-resourced state actors, and notes that some
  Firefox components still use P-256, Curve25519 or RSA-2048 [23].
- **Browsers are changing their rules.** From 15 March 2027 Chrome [24] and
  Edge [25] will stop trusting certificate chains with ECDSA P-256 CA keys.
  Windows will remove trust in the P-256 roots of Microsoft's Trusted Root
  Program on 23 February 2027 [26].
- **The rest of the ecosystem is speeding up.** NIST remains confident in its
  post-quantum standards and announces a more aggressive deprecation timeline
  for the vulnerable ones [27]. Cloudflare moves its full transition from 2029
  to 2027 [28]. Let's Encrypt recommends that clients default to 384-bit ECDSA
  and 3072-bit RSA [29]. According to Bitsight, 43% of 100 million certificates
  issued in April and May 2026 use P-256 keys [30].

### The first wave: first half of 2027

| When | Who | What | Protects |
|------|-----|------|----------|
| early February 2027 | Let's Encrypt | target for Merkle Tree Certificates with ML-DSA [29] | authentication |
| 23 February 2027 | Windows | removes trust in ECDSA P-256 roots [26] | authentication |
| 15 March 2027 | Chrome, Edge | stop trusting chains with ECDSA P-256 CA keys [24][25] | authentication |
| first half of 2027 | Anthropic, OpenAI | PQC migration of their own systems [21] | both |
| end of 2027 | Cloudflare | full post-quantum transition, brought forward from 2029 [28] | both |

Most deadlines concern **certificates and signatures**, that is,
authentication. The distinction matters for the demo's scenario:

- **A forged signature is not retroactive.** It lets an attacker impersonate a
  site while the connection is live. Changing the CAs closes that door from
  then on, and connections that already happened cannot be impersonated after
  the fact.
- **A broken key exchange is retroactive.** Traffic recorded today with a
  classical key exchange (for example ECDHE on P-256) stays exposed even after
  the migration: this is exactly Eve's case. Only a post-quantum or hybrid key
  exchange with ML-KEM, already active **at the time of recording**, protects
  it. According to Cloudflare, 73% of human connections to its network already
  use one [28].

For data that must stay confidential for years, then, the date that matters is
when ML-KEM was switched on, not when the certificates are changed.

### What changes for the demo's scenario

- **"Harvest now, decrypt later" is not only about qubits.** The demo's tables
  say when RSA falls to brute force, classical or quantum. They cannot predict a
  mathematical advance: if the algorithm weakens, traffic Eve has already
  recorded can become readable before any quantum computer exists.
- **The demo's estimates hold only for known attacks.** Statements such as
  "RSA-2048 is out of classical reach" should be read as: with the factoring
  algorithms public in December 2026. Nothing announced explicitly concerns RSA.
- **The demo does not simulate attacks on P-256.** There are no public details
  on cost or time, and the demo does not invent numbers: no preset and no menu
  entry represents this threat.
- **The answer stays the same; the urgency changes.** Post-quantum
  cryptography [14] protects against both routes. Hybrid key exchanges (for
  example X25519 + ML-KEM) stay secure as long as at least one of the two
  components holds.

The news was checked against the primary sources on 9 December 2026. Bitsight
itself stresses that no public break of P-256 has been demonstrated [30].

---

## Layout

```
rsa-demo/
├── README.md              # Italian documentation
├── README_EN.md           # this file
├── CHANGELOG.md           # release notes
├── .github/workflows/     # Docker image publishing
├── docker-compose.yml
├── docker-compose.gpu.yml # override for the GPU variant
├── Dockerfile
├── Dockerfile.gpu         # builds CUDA-MPQS and ships it next to the app
├── requirements.txt
└── app/
    ├── crypto_engine.py   # RSA keygen, RSA+AES hybrid, real factoring (CPU)
    ├── gpu_engine.py      # real factoring on GPU (CUDA-MPQS) + telemetry
    ├── estimator.py       # GNFS and Shor models, hardware catalog, readable durations
    ├── server.py          # FastAPI: handshake, WebSocket relay, attack
    └── static/            # UI (index.html, app.js, style.css)
```

The modules are self-testing:
```bash
python -m app.crypto_engine   # hybrid flow + attack on a toy key
python -m app.estimator       # timing table, anchor check, catalog on RSA-2048
```

## "Real" factoring of large keys

The demo really factors small keys with `sympy` (CPU) and, in the GPU variant,
keys up to 288 bits with **CUDA-MPQS** [5], a quadratic sieve (LGPL-3.0,
Heinrichs and Januszewski, Paderborn University) compiled from source into the
image. The quadratic sieve is the right method up to ~100 digits; beyond that
the Number Field Sieve wins.

To really break an RSA-512 key in your lab you need specialised tools:
**CADO-NFS** (CPU) or the experimental GPU port that appeared in 2026. They are
not included in the image, to keep it light; the point here is to understand
*the mechanism and the timescales*, not to crunch numbers for hours.

---

## Bibliography and sources

### Cryptography and classical factoring

1. R. L. Rivest, A. Shamir, L. Adleman, *A Method for Obtaining Digital
   Signatures and Public-Key Cryptosystems*, Communications of the ACM 21(2),
   1978, pp. 120–126.
2. A. K. Lenstra, H. W. Lenstra Jr. (eds.), *The Development of the Number
   Field Sieve*, Lecture Notes in Mathematics 1554, Springer, 1993.
3. T. Kleinjung et al., *Factorization of a 768-bit RSA modulus*, CRYPTO 2010,
   LNCS 6223, pp. 333–350. [ePrint 2010/006](https://eprint.iacr.org/2010/006).
   Source of the RSA-768 anchor (about 2000 years on a single core).
4. Factorization of RSA-896 (19 September 2026) with a GPU port of CADO-NFS:
   [Integer factorization records](https://en.wikipedia.org/wiki/Integer_factorization_records)
   (Wikipedia). The cost details (up to 2048 GPUs, about 30 GPU-years) come
   from secondary sources; the primary source was not verified.
5. C. Heinrichs, F. Januszewski, *CUDA-MPQS: A GPU-Resident Self-Initializing
   Quadratic Sieve, and the Factorization of RSA-155*,
   [arXiv:2610.07126](https://arxiv.org/abs/2610.07126), 2026. Code:
   [github.com/drjanosch42/cuda-mpqs](https://github.com/drjanosch42/cuda-mpqs)
   (LGPL-3.0). This is the sieve used by the GPU variant.

### Quantum factoring

6. P. W. Shor, *Polynomial-Time Algorithms for Prime Factorization and Discrete
   Logarithms on a Quantum Computer*, SIAM Journal on Computing 26(5), 1997,
   pp. 1484–1509.
7. C. Gidney, M. Ekerå, *How to factor 2048 bit RSA integers in 8 hours using
   20 million noisy qubits*, Quantum 5, 433, 2021.
   [arXiv:1905.09749](https://arxiv.org/abs/1905.09749). Source of the demo's
   quantum model.
8. C. Gidney, *How to factor 2048 bit RSA integers with less than a million
   noisy qubits*, [arXiv:2505.15917](https://arxiv.org/abs/2505.15917), 2025.

### Quantum systems in the catalog

9. IQM Radiance 54 at CINECA:
   [agreement announcement, March 2025](https://www.businesswire.com/news/home/20250317715500/en/Cineca-to-House-Italys-Most-Powerful-Quantum-Computer-IQM-Radiance-54);
   [go-live](https://quantumcomputingreport.com/iqm-radiance-54-superconducting-quantum-computer-goes-live-at-cineca-in-italy/amp/)
   (Quantum Computing Report).
10. Quantinuum Helios: *Helios: A 98-qubit trapped-ion quantum computer*,
    [arXiv:2511.05465](https://arxiv.org/abs/2511.05465), 2025;
    [Quantinuum announcement](https://quantinuum.com/blog/introducing-helios-the-most-accurate-quantum-computer-in-the-world).
11. Google Willow:
    [spec sheet](https://quantumai.google/static/site-assets/downloads/willow-spec-sheet.pdf);
    [Google announcement](https://blog.google/technology/research/google-willow-quantum-chip/),
    December 2024.
12. Pasqal, first-half 2026 results (140-qubit system delivered in Italy):
    [The Quantum Insider](https://thequantuminsider.com/2026/09/24/pasqal-first-half-2026-financial-results/).
13. IBM Heron and Condor:
    [Tom's Hardware overview](https://www.tomshardware.com/tech-industry/quantum-computing/the-future-of-quantum-computing-the-tech-companies-and-roadmaps-that-map-out-a-coherent-quantum-future);
    [vendor benchmark comparison](https://postquantum.com/quantum-computing/quantum-computing-metrics-vendor-benchmarks/)
    (PostQuantum).

### Countermeasures

14. NIST, *FIPS 203: Module-Lattice-Based Key-Encapsulation Mechanism
    Standard*, August 2024. Further reading on the answer to the *harvest now,
    decrypt later* scenario: post-quantum cryptography.

### Classical hardware in the catalog

15. Core counts of AMD EPYC 9965 and AmpereOne A192-32X:
    [Phoronix comparison](https://phoronix.com/review/amd-epyc-9965-ampereone);
    [AMD EPYC page](https://www.amd.com/en/products/processors/server/epyc/data-center-cloud-ai.html).
16. AMD Instinct MI300X:
    [AMD data sheet](https://www.amd.com/content/dam/amd/en/documents/instinct-tech-docs/data-sheets/amd-instinct-mi300x-data-sheet.pdf).
17. Intel Gaudi 3 (128 GB):
    [TechRadar article](https://www.techradar.com/pro/intel-has-a-new-rival-to-nvidias-uber-popular-h100-ai-gpu-meet-gaudi3-with-a-whopping-128gb-ram).
18. TOP500, [November 2026 list](https://top500.org/lists/top500/list/2026/11/)
    (68th edition). Source of rank, cores, Rmax and description of the supercomputers.

### Distribution

19. RunPod, [Expose ports](https://docs.runpod.io/pods/configuration/expose-ports):
    proxy address format, 100-second limit, TCP ports.
20. GitHub, [Configuring a package's access control and visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility).

### AI-assisted cryptanalysis and P-256 (December 2026)

21. Anthropic and OpenAI, *Joint statement on recent advances in cryptography*,
    5 December 2026: [Anthropic](https://www.anthropic.com/news/joint-statement-cryptography),
    [OpenAI](https://openai.com/index/joint-statement-recent-advances-cryptography/).
22. B. Schneier, [*NSA Urging Rapid Transition to Post-Quantum Cryptography*](https://www.schneier.com/blog/archives/2026/12/nsa-urging-transition-to-post-quantum-cryptography.html),
    3 December 2026 (update at the end of the post).
23. Mozilla, [*Accelerating our post-quantum transition*](https://blog.mozilla.org/en/mozilla/post-quantum-transition/),
    3 December 2026.
24. Google, [*Keeping HTTPS Connections Safe in Chrome*](https://blog.google/security/keeping-https-connections-safe-in-chrome/),
    3 December 2026.
25. Microsoft, [*Post-quantum certificate changes coming to Microsoft Edge*](https://blogs.windows.com/msedgedev/2026/12/04/post-quantum-certificate-changes-coming-to-microsoft-edge/),
    4 December 2026.
26. Microsoft Trusted Root Program, [announcements](https://github.com/TrustedRootProgram/Program-Requirements/blob/main/Announcements.md),
    entry of 4 December 2026 on removing ECDSA P-256 roots.
27. NIST, [*Statement on Implications of Recent Research on Cryptographic Security*](https://www.nist.gov/pqc/nist-statement-implications-recent-research-cryptographic-security),
    3 December 2026.
28. Cloudflare, [*Cloudflare will be fully post-quantum in 2027*](https://blog.cloudflare.com/project-quantum-leap/),
    3 December 2026.
29. Let's Encrypt, [*Cryptographic Algorithm Plans and Recommendations*](https://letsencrypt.org/2026/12/03/crypto-algorithms.html),
    3 December 2026.
30. Bitsight, [*No Fire Yet (as of This Writing), but Plenty of Smoke Around NIST's P-256 Elliptic Curve*](https://www.bitsight.com/blog/is-nist-p-256-elliptic-curve-broken),
    4 December 2026.

Entries 1, 2, 6 and 14 are standard bibliographic references, cited without a
link. The figures in the other entries were read on the linked pages on
7 December 2026, those in entries 21–30 on 9 December 2026; core counts and memory sizes of the remaining CPUs and GPUs
come from benchmark tables and specification aggregators, not from vendor data
sheets.

---

*For educational and research purposes only, on systems and keys you own.*

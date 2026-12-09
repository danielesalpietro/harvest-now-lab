# Changelog

## Unreleased

### Documentation

- New section on P-256 and AI-assisted cryptanalysis (December 2026) in both
  READMEs and on both landing pages: what Anthropic, OpenAI, browser vendors,
  NIST and others announced, and why a mathematical advance can make recorded
  traffic readable before any quantum computer exists. Sources 21–30 added to
  the bibliography, checked against the primary pages on 9 December 2026.
- A timeline of the first-half-2027 deadlines, separating authentication
  (certificates, not retroactive) from confidentiality (key exchange,
  retroactive for recorded traffic).
- The landing-page summary now says that the risk map holds for known attacks.

## 1.0.0

First public release of the RSA Hybrid Crypto Lab, an educational "harvest now,
decrypt later" demo: Alice and Bob talk over real hybrid encryption (RSA +
AES-256-GCM) while Eve records the traffic and tries to break RSA offline.

### The demo

- Real hybrid encryption between Alice and Bob, with Eve seeing only ciphertext.
- **Real attacks on CPU** for keys up to 128 bits (SymPy), with a real stopwatch.
- **Real attacks on an NVIDIA GPU** for keys up to 288 bits, using
  [CUDA-MPQS](https://github.com/drjanosch42/cuda-mpqs), with live GPU telemetry
  and sieve progress. Measured on an RTX 2060: RSA-256 in about 20 seconds,
  RSA-288 in about 3 minutes.
- **Estimated attacks** for larger keys, on a catalog of real systems: CPUs,
  GPUs and accelerators, the top TOP500 supercomputers (November 2026), real
  quantum computers and a hypothetical AI + QC hybrid.
- A quantum model based on Shor's algorithm and the Gidney–Ekerå estimate. Real
  quantum machines fail with the qubit gap rather than a time.

### Distribution

- Docker images published to GitHub Container Registry: `latest` (CPU only) and
  `gpu` (NVIDIA + CUDA-MPQS, built for Turing, Ampere, Ada and Hopper cards).
- The GPU image has only been tested on an RTX 2060.
- Limits for network-exposed deployments: concurrent sessions, concurrent CPU
  attacks, GPU queue length and message size, all configurable.

### Documentation

- `README.md` (Italian) and `README_EN.md` (English), with the specifications
  of every simulated system, the model's assumptions and a bibliography.
- A landing page under `docs/` for GitHub Pages.

### Known limitations

- Estimates are orders of magnitude for illustration, not predictions. The
  model's simplifications are listed in the README.
- RSA-320 runs out of memory on a 6 GB GPU with auto-selected parameters.
- RTX 50xx cards are not covered by the published GPU image.
- The demo has no authentication.
- There are no automated tests.

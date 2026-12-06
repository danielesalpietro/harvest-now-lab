"""
crypto_engine.py — RSA + AES ibrido per la demo didattica.

Schema (crittografia ibrida, come nella realtà):
  1. Bob genera una coppia RSA (n, e, d) con n = p*q.
  2. Bob pubblica la chiave pubblica (n, e).
  3. Alice sceglie un SEGRETO di sessione casuale  s ∈ [2, n-2].
  4. Alice incapsula il segreto con RSA:   c = s^e mod n     ("key encapsulation").
  5. Entrambi derivano la chiave simmetrica  K = SHA-256(s).
  6. Il TESTO viaggia cifrato con AES-256-GCM usando K.

Eve (l'attaccante) registra  c  e tutto il traffico AES. Non può leggere nulla
finché non rompe RSA: fattorizza n -> ricava d -> recupera s -> ricostruisce K
-> decifra la trascrizione.

NOTA DIDATTICA: l'incapsulamento qui è "RSA testuale" (senza OAEP) perché deve
funzionare per QUALSIASI dimensione di chiave, comprese quelle giocattolo da 48
bit. In produzione si usa RSA-OAEP / RSA-KEM. Il punto della demo è la
*fattorizzazione*, non il padding.
"""

from __future__ import annotations

import hashlib
import os
import secrets
import time
from dataclasses import dataclass, field
from typing import Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from sympy import randprime, gcd, nextprime

# Esponenti pubblici candidati, dal più "standard" al più piccolo: per le chiavi
# giocattolo phi può essere troppo piccolo per 65537, quindi si scende.
_E_CANDIDATES = [65537, 257, 17, 5, 3]


@dataclass
class RSAKey:
    bits: int
    n: int
    e: int
    d: int
    p: int
    q: int

    @property
    def public(self) -> dict:
        return {"n": self.n, "e": self.e, "bits": self.bits}


def _modinv(a: int, m: int) -> int:
    # Python 3.8+ supporta pow(a, -1, m)
    return pow(a, -1, m)


def generate_key(bits: int) -> RSAKey:
    """Genera una coppia RSA di 'bits' bit (manuale, via sympy: nessun minimo imposto)."""
    if bits < 16:
        raise ValueError("Troppo piccola: usa almeno 16 bit.")
    half = bits // 2
    low = 1 << (half - 1)
    high = (1 << half) - 1

    # due primi distinti ~half bit l'uno -> n ~ bits bit
    p = randprime(low, high)
    q = randprime(low, high)
    while q == p:
        q = nextprime(q)

    n = p * q
    phi = (p - 1) * (q - 1)

    e = next((cand for cand in _E_CANDIDATES if cand < phi and gcd(cand, phi) == 1), None)
    if e is None:
        raise ValueError("Impossibile scegliere e per questa dimensione.")

    d = _modinv(e, phi)
    return RSAKey(bits=n.bit_length(), n=n, e=int(e), d=d, p=int(p), q=int(q))


# --------------------------------------------------------------------------- #
#  Incapsulamento del segreto di sessione + derivazione chiave AES
# --------------------------------------------------------------------------- #

def _secret_to_key(s: int) -> bytes:
    """K = SHA-256(rappresentazione in byte del segreto)."""
    length = max(1, (s.bit_length() + 7) // 8)
    return hashlib.sha256(s.to_bytes(length, "big")).digest()  # 32 byte -> AES-256


def encapsulate(pub: dict) -> dict:
    """Alice: sceglie s casuale, lo incapsula con RSA, deriva K."""
    n, e = pub["n"], pub["e"]
    # segreto casuale pieno-range in [2, n-2]
    s = 2 + secrets.randbelow(n - 3)
    c = pow(s, e, n)
    key = _secret_to_key(s)
    return {"s": s, "c": c, "key": key}


def decapsulate(key: RSAKey, c: int) -> dict:
    """Bob (con la chiave privata) oppure Eve (dopo averla ricostruita)."""
    s = pow(c, key.d, key.n)
    return {"s": s, "key": _secret_to_key(s)}


# --------------------------------------------------------------------------- #
#  Canale dati AES-256-GCM
# --------------------------------------------------------------------------- #

def aes_encrypt(key: bytes, plaintext: str) -> dict:
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    return {"nonce": nonce.hex(), "ct": ct.hex()}


def aes_decrypt(key: bytes, nonce_hex: str, ct_hex: str) -> str:
    nonce = bytes.fromhex(nonce_hex)
    ct = bytes.fromhex(ct_hex)
    return AESGCM(key).decrypt(nonce, ct, None).decode("utf-8")


# --------------------------------------------------------------------------- #
#  Attacco reale: fattorizzazione del modulo
# --------------------------------------------------------------------------- #

@dataclass
class FactorResult:
    ok: bool
    p: Optional[int] = None
    q: Optional[int] = None
    seconds: float = 0.0
    error: str = ""


def factor_modulus(n: int, timeout_hint: float = 120.0) -> FactorResult:
    """
    Fattorizzazione REALE con sympy (va bene per chiavi piccole/giocattolo).
    Ritorna i due primi e il tempo di calcolo misurato.
    """
    from sympy import factorint

    t0 = time.perf_counter()
    try:
        factors = factorint(n)
        elapsed = time.perf_counter() - t0
        primes = []
        for prime, mult in factors.items():
            primes.extend([int(prime)] * mult)
        if len(primes) == 2:
            primes.sort()
            return FactorResult(ok=True, p=primes[0], q=primes[1], seconds=elapsed)
        return FactorResult(ok=False, seconds=elapsed,
                            error=f"Attesi 2 fattori primi, trovati {len(primes)}: {primes}")
    except Exception as exc:  # pragma: no cover
        return FactorResult(ok=False, seconds=time.perf_counter() - t0, error=str(exc))


def recover_private_key(n: int, e: int, p: int, q: int) -> RSAKey:
    """Da (p, q) ricostruisce la chiave privata completa."""
    phi = (p - 1) * (q - 1)
    d = _modinv(e, phi)
    return RSAKey(bits=n.bit_length(), n=n, e=e, d=d, p=p, q=q)


if __name__ == "__main__":
    # Autotest rapido dell'intero flusso ibrido + attacco su chiave giocattolo.
    print("== Autotest crypto_engine ==")
    k = generate_key(48)
    print(f"chiave: {k.bits} bit  n={k.n}  e={k.e}")

    enc = encapsulate(k.public)
    msg = "Messaggio segreto di laboratorio 🧪"
    box = aes_encrypt(enc["key"], msg)
    print(f"incapsulato c={enc['c']}  ciphertext={box['ct'][:32]}...")

    # Bob legge
    dec = decapsulate(k, enc["c"])
    assert dec["key"] == enc["key"], "la derivazione chiave di Bob non combacia!"
    assert aes_decrypt(dec["key"], box["nonce"], box["ct"]) == msg
    print("Bob ha decifrato correttamente.")

    # Eve attacca
    fr = factor_modulus(k.n)
    assert fr.ok, fr.error
    ek = recover_private_key(k.n, k.e, fr.p, fr.q)
    edec = decapsulate(ek, enc["c"])
    recovered = aes_decrypt(edec["key"], box["nonce"], box["ct"])
    assert recovered == msg
    print(f"Eve ha fattorizzato n in {fr.seconds*1000:.1f} ms e letto: {recovered!r}")
    print("OK ✓")

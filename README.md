# RSA Hybrid Crypto Lab 🔐

Demo didattica in container Docker: due sistemi (**Alice** e **Bob**) comunicano
con crittografia **ibrida reale** (RSA per lo scambio chiave + AES-256-GCM per i
dati), mentre **Eve** intercetta tutto sul filo e prova a rompere RSA *offline*
fattorizzando il modulo.

Mostra in modo tangibile i concetti della discussione di partenza: perché
violare RSA non significa decifrare automaticamente i dati, perché la dimensione
della chiave è tutto, e perché RSA-896 è caduta nel 2026 mentre RSA-2048 no.

---

## Avvio

```bash
docker compose up --build
```

Poi apri **http://localhost:8000**

(oppure senza compose: `docker build -t rsa-lab . && docker run -p 8000:8000 rsa-lab`)

---

## Come si usa

1. **Tipo di chiave** (tendina): da RSA-48 giocattolo fino a RSA-2048.
   - ≤ 128 bit → Eve fattorizza **davvero** con un cronometro **reale**.
   - ≥ 256 bit → attacco con **stima** e cronometro **virtuale**.
2. **Hardware dell'attaccante** (tendina CPU/GPU) + **numero di core/GPU**.
3. Premi **① Genera chiavi & connetti** → Bob pubblica la chiave, Alice
   incapsula il segreto, l'handshake parte.
4. Scrivi nella casella di **Alice**: il testo viaggia cifrato in tempo reale,
   appare decifrato in **Bob**, e scorre come ciphertext illeggibile in **Eve**.
5. Premi **② Attacca (Eve)**:
   - chiave piccola → la rompe sul serio e ti mostra `p`, `q`, il tempo reale e
     il messaggio decifrato;
   - chiave grande → ti mostra il **tempo stimato** (secondi … secoli … × età
     dell'universo). Se è entro un orizzonte plausibile, **⏩ Simula (accelerato)**
     comprime l'attesa e rivela cosa otterrebbe Eve; altrimenti i dati restano
     illeggibili.

### Prova queste combinazioni
| Chiave | Hardware | Risultato |
|--------|----------|-----------|
| RSA-64 | qualsiasi | rotta in millisecondi, reale |
| RSA-896 | Laptop 4 core | ~20 millenni → al sicuro |
| RSA-896 | 2048× GPU | **~10 giorni** → cade (come il record reale del 2026) |
| RSA-1024 | 2048× GPU | ~300 giorni → cade (a caro prezzo) |
| RSA-2048 | 2048× GPU | ~10⁶ millenni → irraggiungibile |
| RSA-2048 | Laptop 4 core | ≈ 51.500× l'età dell'universo |

---

## Lo schema crittografico

```
Bob:   genera (n=p·q, e, d)  e pubblica (n, e)
Alice: sceglie s casuale  →  c = s^e mod n   (incapsulamento RSA)
       K = SHA-256(s)                         (chiave di sessione AES-256)
       testo → AES-256-GCM(K)                 (il canale dati)
Eve:   registra c e tutti i pacchetti AES. Per leggere deve:
       fattorizzare n → p,q → d → s = c^d mod n → K → decifrare
```

> **Nota didattica.** L'incapsulamento usa RSA "testuale" (senza OAEP) per
> funzionare a qualsiasi dimensione, comprese quelle giocattolo; in produzione
> si usa RSA-OAEP / un KEM. Il cuore della demo è la *fattorizzazione*.

## Le stime dei tempi

Modello basato sulla complessità del **General Number Field Sieve**
`L(N)=exp((64/9)^⅓·(ln N)^⅓·(ln ln N)^⅔)`, ancorato a due fatti reali:

- **RSA-768** ≈ 2000 core-anni di CPU (fattorizzata nel 2009);
- **RSA-896** ≈ 56 GPU-anni, cioè ~2048 GPU per ~10 giorni (record di settembre 2026).

Sono **ordini di grandezza a scopo illustrativo**, non previsioni esatte. Una
GPU viene stimata equivalente a ~1450 core CPU per questo tipo di calcolo
(derivato dall'ancoraggio RSA-896).

---

## Struttura

```
rsa-demo/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
└── app/
    ├── crypto_engine.py   # RSA keygen, ibrido RSA+AES, fattorizzazione reale
    ├── estimator.py       # modello GNFS, CPU/GPU, durate leggibili
    ├── server.py          # FastAPI: handshake, relay WebSocket, attacco
    └── static/            # UI (index.html, app.js, style.css)
```

I moduli sono autotestabili:
```bash
python -m app.crypto_engine   # flusso ibrido + attacco su chiave giocattolo
python -m app.estimator       # tabella dei tempi + controllo ancore
```

## Fattorizzazione "vera" delle chiavi grandi

La demo fattorizza sul serio solo le chiavi piccole (con `sympy`, incluso).
Per rompere davvero una RSA-512 nel tuo lab servono strumenti specializzati:
**CADO-NFS** (CPU) o il port GPU sperimentale apparso nel 2026. Non sono inclusi
nell'immagine per tenerla leggera; il punto qui è capire *il meccanismo e i
tempi*, non macinare numeri per ore.

---

*Solo per scopi didattici e di ricerca su sistemi e chiavi di tua proprietà.*

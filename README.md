# RSA Hybrid Crypto Lab 🔐

🇬🇧 [English version](README_EN.md) · 🌐 [Pagina di presentazione](https://danielesalpietro.github.io/harvest-now-lab/)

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

### Variante GPU (NVIDIA)

Con una GPU NVIDIA Eve può fattorizzare **davvero** anche chiavi oltre i 128 bit,
usando [CUDA-MPQS](https://github.com/drjanosch42/cuda-mpqs), un crivello
quadratico che gira interamente sulla scheda:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

Servono i driver NVIDIA sull'host e il supporto GPU di Docker (Docker Desktop
con WSL2 su Windows, NVIDIA Container Toolkit su Linux). La prima build scarica
l'immagine `nvidia/cuda` (~4 GB) e compila il crivello. Per schede diverse dalla
serie RTX 20xx cambia `GPU_TARGET` in `docker-compose.gpu.yml`.

Se la GPU non c'è la demo funziona comunque: resta solo la fattorizzazione su CPU.

Tempi misurati su una **RTX 2060 (6 GB)**, una chiave per taglia:

| Chiave | Tempo reale | Note |
|--------|-------------|------|
| RSA-160 | ~1 s | |
| RSA-192 | ~4 s | |
| RSA-224 | ~4 s | |
| RSA-256 | ~20 s | |
| RSA-288 | ~3 min | limite predefinito dell'attacco reale |
| RSA-320 | — | memoria GPU esaurita con i parametri automatici |

Variabili d'ambiente utili (servizio `rsa-lab`):

| Variabile | Default | Significato |
|-----------|---------|-------------|
| `GPU_MAX_BITS` | `288` | taglia massima attaccata davvero sulla GPU |
| `GPU_DEMO_BITS` | `192,224,288` | taglie extra aggiunte alla tendina |
| `GPU_TIME_BUDGET_S` | `900` | tempo massimo per un attacco |
| `GPU_FACTOR_ARGS` | *(vuoto)* | argomenti extra per `cuda-mpqs` |

### Immagini pronte

A ogni release le immagini vengono pubblicate su GitHub Container Registry dal
workflow `.github/workflows/publish-images.yml`, quindi non serve compilare nulla:

```bash
# solo CPU
docker run -p 8000:8000 ghcr.io/danielesalpietro/harvest-now-lab:latest

# con GPU NVIDIA
docker run --gpus all -p 8000:8000 ghcr.io/danielesalpietro/harvest-now-lab:gpu
```

| Tag | Contenuto |
|-----|-----------|
| `latest`, `1.0.0`, `1.0` | solo CPU |
| `gpu`, `1.0.0-gpu`, `1.0-gpu` | NVIDIA + CUDA-MPQS |

L'immagine GPU è compilata con CUDA 12.6 per più architetture: Turing (RTX 20xx),
Ampere (RTX 30xx, A100), Ada (RTX 40xx) e Hopper (H100). Le RTX 50xx non sono
comprese, perché richiedono una versione più recente di CUDA. **È stata provata
solo su una RTX 2060**: sulle altre schede dovrebbe funzionare, ma non è verificato.
Con più memoria video si può alzare `GPU_MAX_BITS` oltre 288, anche questo da provare.
La parte che gira su CPU è compilata per il livello `x86-64-v2` (SSE4.2), così
l'immagine funziona anche su processori datati, privi di AVX2.

### RunPod

Per avviare la demo su un pod con GPU, crea un template con questi valori:

| Campo | Valore |
|-------|--------|
| Container Image | `ghcr.io/danielesalpietro/harvest-now-lab:gpu` |
| Container Disk | 5 GB |
| Volume | nessuno: la demo non salva dati |
| Expose HTTP Ports | `8000` |
| Start Command | vuoto: l'immagine avvia già il server |

La demo risponde su `https://[POD_ID]-8000.proxy.runpod.net` [19]. Tre avvertenze:

- **Visibilità del pacchetto.** Alla prima pubblicazione GitHub può creare il
  pacchetto come privato anche se il repository è pubblico [20]. Va reso pubblico
  dalle impostazioni del pacchetto, altrimenti RunPod chiede le credenziali del registro.
- **WebSocket.** La demo usa un WebSocket, e il proxy HTTP di RunPod passa da
  Cloudflare con un limite di 100 secondi; la documentazione non garantisce che i
  WebSocket funzionino lì. Se la pagina mostra «Errore di connessione WebSocket»,
  sposta la porta 8000 in *Expose TCP Ports* e usa l'indirizzo IP e la porta
  esterna che RunPod assegna.
- **Non provato su RunPod.** Queste istruzioni seguono la documentazione, non una prova diretta.

### Demo esposta in rete

La demo **non ha autenticazione**: chiunque conosca l'indirizzo può usarla, GPU
compresa. Per questo ha dei limiti, regolabili con variabili d'ambiente:

| Variabile | Default | Significato |
|-----------|---------|-------------|
| `MAX_SESSIONS` | `64` | connessioni contemporanee; le altre vengono rifiutate |
| `CPU_ATTACK_SLOTS` | `2` | fattorizzazioni su CPU contemporanee |
| `GPU_MAX_QUEUE` | `4` | attacchi GPU ammessi tra quello in corso e quelli in attesa |
| `MAX_TEXT_CHARS` | `4000` | lunghezza massima del messaggio di Alice |

I limiti contengono l'abuso, non lo impediscono. Su un servizio a consumo come
RunPod il pod costa finché è acceso: spegnilo quando la demo non serve.

---

## Come si usa

1. **Tipo di chiave** (tendina): da RSA-48 giocattolo fino a RSA-2048.
   - ≤ 128 bit → Eve fattorizza **davvero** sulla CPU, con un cronometro **reale**.
   - fino a 288 bit, solo nella variante GPU → Eve fattorizza **davvero** sulla
     scheda, con utilizzo, memoria, temperatura e avanzamento del crivello in diretta.
   - oltre → attacco con **stima** e cronometro **virtuale**.
2. **Hardware dell'attaccante**: dipende dalla chiave.
   - Attacchi reali: è la macchina su cui gira la demo, ad esempio
     «1× RTX 2060 (CUDA-MPQS)» oppure «CPU · questa macchina (SymPy)».
   - Stime: scegli un sistema dal [catalogo simulato](#i-sistemi-simulati)
     (CPU, supercomputer della TOP500, GPU e acceleratori, computer quantistici
     reali, ibrido AI + QC ipotetico) e, per i sistemi classici, il **numero di unità**.
3. Premi **① Genera chiavi & connetti** → Bob pubblica la chiave, Alice
   incapsula il segreto, l'handshake parte.
4. Scrivi nella casella di **Alice**: il testo viaggia cifrato in tempo reale,
   appare decifrato in **Bob**, e scorre come ciphertext illeggibile in **Eve**.
5. Premi **② Attacca (Eve)**:
   - chiave piccola → la rompe sul serio e ti mostra `p`, `q`, il tempo reale e
     il messaggio decifrato;
   - chiave grande, hardware classico → ti mostra il **tempo stimato** (secondi …
     secoli … × età dell'universo). Se è entro un orizzonte plausibile,
     **⏩ Simula (accelerato)** comprime l'attesa e rivela cosa otterrebbe Eve;
     altrimenti i dati restano illeggibili;
   - chiave grande, computer quantistico reale → l'attacco fallisce e ti mostra
     il **divario di qubit**: quanti ne ha la macchina e quanti ne servirebbero.

### Prova queste combinazioni
| Chiave | Hardware | Risultato |
|--------|----------|-----------|
| RSA-64 | CPU di questa macchina | rotta in millisecondi, reale |
| RSA-256 | 1× RTX 2060 (CUDA-MPQS) | rotta in ~20 s, reale (variante GPU) |
| RSA-896 | 1× Laptop (4 core) | ~20 millenni → al sicuro |
| RSA-896 | 2048× GPU da data center | **~10 giorni** → cade (come il record reale del 2026) |
| RSA-1024 | 2048× GPU da data center | ~300 giorni → cade (a caro prezzo) |
| RSA-1024 | 4× AMD EPYC 9965 (768 core) | ~3 millenni → al sicuro |
| RSA-1024 | 1× LineShine, primo della TOP500 | ~65 giorni → cade |
| RSA-1024 | 1× Leonardo (CINECA) | ~1,3 anni → cade, con molta pazienza |
| RSA-2048 | 2048× GPU da data center | ~10⁶ millenni → irraggiungibile |
| RSA-2048 | 1× Laptop (4 core) | ≈ 51.500× l'età dell'universo |
| RSA-2048 | IBM Condor (1.121 qubit) | qubit insufficienti: ne servono ~20 milioni |
| RSA-2048 | Ibrido AI + QC (ipotetico) | **~8 ore** con ~20 milioni di qubit → cade, ma la macchina non esiste |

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
`L(N)=exp((64/9)^⅓·(ln N)^⅓·(ln ln N)^⅔)` [2], ancorato a due fatti reali:

- **RSA-768** ≈ 2000 core-anni di CPU (fattorizzata nel 2009) [3];
- **RSA-896** ≈ 56 GPU-anni, cioè ~2048 GPU per ~10 giorni (record di settembre 2026) [4].

Sono **ordini di grandezza a scopo illustrativo**, non previsioni esatte. Una
GPU viene stimata equivalente a ~1450 core CPU per questo tipo di calcolo
(derivato dall'ancoraggio RSA-896).

> **Nota sull'ancora RSA-896.** I 56 GPU-anni sono il prodotto 2048 GPU × 10
> giorni, cioè un limite superiore: le fonti secondarie consultate parlano di
> *fino a* 2048 GPU e di circa 30 GPU-anni complessivi [4]. Con 30 GPU-anni le
> stime su GPU scenderebbero di circa la metà; gli ordini di grandezza non cambiano.

---

## I sistemi simulati

Il catalogo «Hardware dell'attaccante» serve solo per le **stime**: nessuno di
questi sistemi viene usato davvero dalla demo. È definito in
`app/estimator.py` (`HARDWARE_PRESETS`).

**Regola unica del modello: conta solo il numero di unità.**

- **CPU**: ogni core vale un core dell'ancora RSA-768, qualunque sia marca,
  architettura o anno. I core «performance» ed «efficiency» contano uguale.
- **Supercomputer**: contano i core totali dichiarati nella classifica TOP500,
  trattati tutti come core CPU.
- **GPU e acceleratori**: ogni scheda vale una GPU dell'ancora RSA-896,
  qualunque sia il modello.
- **Computer quantistici**: conta il numero di qubit fisici dichiarato dal
  costruttore.

Non esistono misure pubbliche di fattorizzazione per ciascun modello, quindi la
demo **non inventa velocità relative** fra marche. Le conseguenze sono dichiarate:
le stime per le CPU moderne sono pessimistiche (un core del 2025 è più veloce di
uno del 2009), e due GPU molto diverse danno lo stesso tempo. Le specifiche
riportate sotto sono informative e non entrano nel calcolo, salvo core e qubit.

### CPU

| Modello | Produttore | Core | Note |
|---------|------------|------|------|
| Laptop generico | — | 4 | riferimento «macchina qualunque» |
| Core i9-14900K | Intel | 24 | 8 P-core + 16 E-core, 32 thread |
| Xeon 6980P | Intel | 128 | 256 thread, server |
| Ryzen 9 9950X | AMD | 16 | Zen 5, desktop |
| EPYC 9965 | AMD | 192 | 384 thread, Zen 5c, server [15] |
| M4 Max | Apple | 16 | 12 P-core + 4 E-core, ARM |
| AmpereOne A192-32X | Ampere | 192 | ARM, server [15] |

### Supercomputer (TOP500, novembre 2026)

I primi dieci della classifica TOP500 di novembre 2026 [18], più tre sistemi
europei di interesse: Leonardo e LISA del CINECA e MareNostrum 5 di Barcellona.
Core e prestazioni sono quelli stampati nella classifica; l'ultima colonna è la
stima della demo, non un dato misurato.

| Pos. | Sistema | Sede | Paese | Core | Rmax (PFlop/s) | Processori e acceleratori | RSA-1024 nel modello |
|------|---------|------|-------|------|----------------|---------------------------|----------------------|
| 1 | LineShine | NSCS Shenzhen | Cina | 13.789.440 | 2.198,40 | LX2 304C, LingQi | ~65 giorni |
| 2 | El Capitan | DOE/NNSA/LLNL | USA | 11.340.000 | 1.809,00 | AMD EPYC 24C, AMD Instinct MI300A | ~79 giorni |
| 3 | Frontier | DOE/SC/Oak Ridge | USA | 9.066.176 | 1.353,00 | AMD EPYC 64C, AMD Instinct MI250X | ~98 giorni |
| 4 | Aurora | DOE/SC/Argonne | USA | 9.264.128 | 1.012,00 | Xeon CPU Max 9470, Intel Data Center GPU Max | ~96 giorni |
| 5 | JUPITER Booster | EuroHPC/FZJ | Germania | 4.801.344 | 1.000,00 | NVIDIA GH200 Superchip | ~186 giorni |
| 6 | HPC7 | Eni | Italia | 3.461.472 | 571,50 | AMD EPYC 24C, AMD Instinct MI300A | ~258 giorni |
| 7 | Eagle | Microsoft Azure | USA | 2.073.600 | 561,20 | Xeon Platinum 8480C, NVIDIA H100 | ~1,2 anni |
| 8 | HPC6 | Eni | Italia | 3.143.520 | 477,90 | AMD EPYC 64C, AMD Instinct MI250X | ~284 giorni |
| 9 | Fugaku | RIKEN R-CCS | Giappone | 7.630.848 | 442,01 | Fujitsu A64FX 48C (senza acceleratori) | ~117 giorni |
| 10 | Alps | CSCS | Svizzera | 2.121.600 | 434,90 | NVIDIA Grace 72C, NVIDIA GH200 Superchip | ~1,2 anni |
| 13 | Leonardo | EuroHPC/CINECA | Italia | 1.824.768 | 241,20 | Xeon Platinum 8358, NVIDIA A100 | ~1,3 anni |
| 18 | MareNostrum 5 ACC | EuroHPC/BSC | Spagna | 663.040 | 175,30 | Xeon Platinum 8460Y+, NVIDIA H100 | ~3,7 anni |
| 49 | LISA | EuroHPC/CINECA | Italia | 191.232 | 56,88 | Xeon Platinum 8558, NVIDIA H100 | ~12,8 anni |

Due avvertenze sul modello:

- il valore «Cores» della TOP500 **comprende i core degli acceleratori**, e la
  demo li tratta tutti come core CPU dell'ancora. Per i sistemi basati su GPU
  questo sottostima la potenza che il modello stesso attribuirebbe alle schede:
  le stime sono quindi prudenti;
- un supercomputer non viene mai dedicato per mesi a un solo calcolo: il tempo
  indicato presuppone l'uso esclusivo dell'intera macchina.

Google e IBM non compaiono fra i primi 100 della classifica, né come sede né
come costruttore; Microsoft è presente con Eagle e con altri tre sistemi Azure
oltre la cinquantesima posizione.

### GPU e acceleratori

| Modello | Produttore | Memoria | Unità predefinite | Note |
|---------|------------|---------|-------------------|------|
| GPU da data center | — | — | 2048 | scenario del record RSA-896 [4] |
| RTX 4090 | NVIDIA | 24 GB | 1 | CUDA |
| H100 | NVIDIA | 80 GB HBM3 | 8 | CUDA, data center |
| Radeon RX 7900 XTX | AMD | 24 GB GDDR6 | 1 | non CUDA |
| Instinct MI300X | AMD | 192 GB HBM3 | 8 | non CUDA [16] |
| Gaudi 3 | Intel | 128 GB HBM2e | 8 | acceleratore per AI, non CUDA [17] |

I crivelli GPU pubblici, compreso quello usato da questa demo [5], sono scritti
per **CUDA**, cioè per schede NVIDIA. Per gli acceleratori AMD e Intel
l'equivalenza «una scheda = una GPU dell'ancora» è puramente ipotetica, e la
demo lo segnala al momento dell'attacco. Gaudi 3 inoltre è progettato per
carichi di AI, non per calcolo generico su interi.

### Computer quantistici reali

| Sistema | Tecnologia | Qubit fisici | Dati dichiarati | Stato | Fonte |
|---------|------------|--------------|-----------------|-------|-------|
| IQM Radiance 54 (QPU «NOX») | superconduttori | 54 | integrato con il supercomputer Leonardo | operativo al CINECA di Bologna, inaugurato a giugno 2026 | [9] |
| Quantinuum Helios | ioni intrappolati ¹³⁷Ba⁺, architettura QCCD | 98 | fedeltà di gate 99,9975% (1 qubit) e 99,921% (2 qubit), connettività tutti-con-tutti | annunciato a novembre 2025 | [10] |
| Google Willow | superconduttori | 105 | errore medio del gate CZ 0,33%, T1 medio 98 µs | annunciato a dicembre 2024 | [11] |
| Pasqal | atomi neutri | 140 | sistema consegnato in Italia per l'integrazione con Leonardo | consegnato nel 2026 | [12] |
| IBM Heron r2 | superconduttori (transmon a frequenza fissa) | 156 | — | in servizio | [13] |
| IBM Condor | superconduttori | 1.121 | dimostratore di scala, non un sistema di produzione | presentato a dicembre 2023 | [13] |

Dove la colonna «Dati dichiarati» riporta «—» non ho trovato un dato
verificabile nelle fonti consultate. I qubit sono quelli **fisici e rumorosi**
dichiarati dai costruttori, verificati sulle fonti il 7 dicembre 2026.

**Perché l'attacco fallisce.** L'algoritmo di Shor [6] richiede qubit *logici*,
protetti da correzione d'errore; ogni qubit logico costa migliaia di qubit
fisici. La stima di riferimento [7] assume errore di gate dello 0,1%, ciclo del
codice di superficie di 1 µs, tempo di reazione di 10 µs e una griglia planare
con connettività tra primi vicini. Su queste basi:

| Chiave | Qubit fisici necessari (modello) | Tempo (modello) | Divario rispetto a IBM Condor (1.121) |
|--------|----------------------------------|-----------------|----------------------------------------|
| RSA-512 | ~5 milioni | ~30 minuti | ~4.500× |
| RSA-1024 | ~10 milioni | ~2 ore | ~8.900× |
| RSA-2048 | ~20 milioni | ~8 ore | ~17.800× |
| RSA-4096 | ~40 milioni | ~1,3 giorni | ~35.700× |

Il numero di qubit sottostima il divario reale: le macchine di oggi non hanno
ancora la correzione d'errore su questa scala. Per questo la demo, davanti a un
computer quantistico reale, non mostra un tempo ma i qubit mancanti.

### Il preset «Ibrido AI + QC» (ipotetico)

È lo scenario *harvest now, decrypt later*: Eve registra oggi e decifra quando
esisterà un computer quantistico abbastanza grande. Il preset **non descrive una
macchina reale**. Usa l'algoritmo di Shor [6] con la stima di Gidney ed Ekerå [7]:

- tempo scalato con la profondità di misura del loro circuito, `500·n² + n²·lg n`,
  ancorata a 8 ore per `n = 2048`;
- qubit fisici scalati linearmente, ancorati a 20 milioni per `n = 2048`.

Entrambe le scalature sono semplificazioni didattiche: l'articolo fornisce stime
puntuali, non una legge valida per ogni taglia.

Nel sistema ibrido il computer quantistico trova il periodo, mentre la parte
classica (qui l'«AI») decodifica gli errori in tempo reale e ottimizza i
circuiti. Il contributo dell'AI **non è quantificato** nel modello. Una stima più
recente [8] scende sotto il milione di qubit al prezzo di circa una settimana di
calcolo, con le stesse ipotesi fisiche: l'ordine di grandezza resta lontano
dalle macchine di oggi.

---

## Oltre il quantistico: P-256 e la crittanalisi con l'AI

La demo mette in scena un solo modo in cui i dati registrati da Eve possono
diventare leggibili: un computer quantistico abbastanza grande. All'inizio di
dicembre 2026 è emerso un secondo modo, che **non richiede hardware quantistico**:
una scoperta matematica che indebolisce l'algoritmo stesso.

### Che cosa è successo (3–5 dicembre 2026)

- **Anthropic e OpenAI**, in una dichiarazione congiunta [21], dicono di aver
  trovato ciascuna per conto proprio, provando modelli non ancora rilasciati,
  debolezze nella **matematica** di crittosistemi in uso, non nelle loro
  implementazioni. Le scoperte non toccano gli standard post-quantistici del
  NIST. Le due aziende hanno portato al primo semestre 2027 la migrazione PQC
  dei propri sistemi.
- **Gli algoritmi colpiti non sono stati resi pubblici.** Gli indizi puntano a
  **ECDSA/ECDH sulla curva P-256**. Bruce Schneier riferisce di aver saputo da
  una fonte affidabile che P-256 è stata rotta, senza conoscerne i dettagli
  [22]. Mozilla ritiene che almeno un crittosistema asimmetrico molto diffuso
  possa essere ormai alla portata di attori statali con grandi risorse, e
  ricorda che alcuni componenti di Firefox usano ancora P-256, Curve25519 o
  RSA-2048 [23].
- **I browser cambiano le regole.** Dal 15 marzo 2027 Chrome [24] ed Edge [25]
  smetteranno di fidarsi delle catene di certificati con chiavi di CA ECDSA
  P-256. Windows toglierà la fiducia alle root P-256 del Trusted Root Program
  Microsoft il 23 febbraio 2027 [26].
- **Il resto dell'ecosistema accelera.** Il NIST resta fiducioso nei suoi
  standard post-quantistici e annuncia un calendario di dismissione più
  aggressivo per quelli vulnerabili [27]. Cloudflare anticipa la transizione
  completa dal 2029 al 2027 [28]. Let's Encrypt raccomanda ai client di usare
  per default ECDSA a 384 bit e RSA a 3072 bit [29]. Secondo Bitsight il 43% di
  100 milioni di certificati emessi tra aprile e maggio 2026 usa chiavi P-256
  [30].

### La prima ondata: primo semestre 2027

| Quando | Chi | Che cosa | Protegge |
|--------|-----|----------|----------|
| inizio febbraio 2027 | Let's Encrypt | obiettivo per i certificati Merkle Tree con ML-DSA [29] | autenticazione |
| 23 febbraio 2027 | Windows | rimozione della fiducia nelle root ECDSA P-256 [26] | autenticazione |
| 15 marzo 2027 | Chrome, Edge | stop alle catene con chiavi di CA ECDSA P-256 [24][25] | autenticazione |
| primo semestre 2027 | Anthropic, OpenAI | migrazione PQC dei propri sistemi [21] | entrambe |
| fine 2027 | Cloudflare | transizione post-quantistica completa, anticipata dal 2029 [28] | entrambe |

La maggior parte delle scadenze riguarda **certificati e firme**, cioè
l'autenticazione. La distinzione conta per lo scenario della demo:

- **Una firma falsificata non è retroattiva.** Serve a impersonare un sito
  mentre la connessione è in corso. Cambiare le CA chiude questa porta da quel
  momento in poi, e le connessioni già avvenute non si possono impersonare a
  posteriori.
- **Uno scambio chiave rotto è retroattivo.** Il traffico registrato oggi con
  uno scambio chiave classico (ad esempio ECDHE su P-256) resta esposto anche
  dopo la migrazione: è proprio il caso di Eve. Lo protegge solo uno scambio
  chiave post-quantistico o ibrido con ML-KEM già attivo **al momento della
  registrazione**. Secondo Cloudflare il 73% delle connessioni umane verso la sua
  rete lo usa già [28].

Per i dati che devono restare riservati per anni, la data che conta è quindi
quella in cui si attiva ML-KEM, non quella in cui si cambiano i certificati.

### Che cosa cambia per lo scenario della demo

- **«Harvest now, decrypt later» non dipende solo dai qubit.** Le tabelle della
  demo dicono quando RSA cade per forza bruta, classica o quantistica. Non possono
  prevedere un progresso matematico: se l'algoritmo si indebolisce, il traffico
  già registrato da Eve può diventare leggibile prima di qualunque computer
  quantistico.
- **Le stime della demo valgono solo per gli attacchi noti.** Le frasi «RSA-2048
  è irraggiungibile con mezzi classici» vanno lette così: con gli algoritmi di
  fattorizzazione pubblici a dicembre 2026. Nulla di quanto annunciato riguarda
  esplicitamente RSA.
- **La demo non simula attacchi a P-256.** Non esistono dettagli pubblici su
  costo o tempi, e la demo non inventa numeri: nessun preset e nessuna tendina
  rappresentano questa minaccia.
- **La risposta non cambia, cambia l'urgenza.** La crittografia
  post-quantistica [14] protegge da entrambe le strade. Gli scambi chiave ibridi
  (ad esempio X25519 + ML-KEM) restano sicuri finché regge almeno una delle due
  componenti.

Le notizie sono state verificate sulle fonti primarie il 9 dicembre 2026.
Bitsight stessa sottolinea che nessuna rottura pubblica di P-256 è stata
dimostrata [30].

---

## Struttura

```
rsa-demo/
├── README.md              # questo file
├── README_EN.md           # versione inglese
├── CHANGELOG.md           # note di rilascio
├── .github/workflows/     # pubblicazione delle immagini Docker
├── docker-compose.yml
├── docker-compose.gpu.yml # override per la variante GPU
├── Dockerfile
├── Dockerfile.gpu         # compila CUDA-MPQS e lo affianca all'app
├── requirements.txt
└── app/
    ├── crypto_engine.py   # RSA keygen, ibrido RSA+AES, fattorizzazione reale (CPU)
    ├── gpu_engine.py      # fattorizzazione reale su GPU (CUDA-MPQS) + telemetria
    ├── estimator.py       # modello GNFS e Shor, catalogo hardware, durate leggibili
    ├── server.py          # FastAPI: handshake, relay WebSocket, attacco
    └── static/            # UI (index.html, app.js, style.css)
```

I moduli sono autotestabili:
```bash
python -m app.crypto_engine   # flusso ibrido + attacco su chiave giocattolo
python -m app.estimator       # tabella dei tempi, controllo ancore, catalogo su RSA-2048
```

## Fattorizzazione "vera" delle chiavi grandi

La demo fattorizza sul serio le chiavi piccole con `sympy` (CPU) e, nella
variante GPU, quelle fino a 288 bit con **CUDA-MPQS** [5], un crivello
quadratico (LGPL-3.0, Heinrichs e Januszewski, Università di Paderborn)
compilato nell'immagine da sorgente. Il crivello quadratico è il metodo giusto
fino a ~100 cifre; oltre vince il Number Field Sieve.

Per rompere davvero una RSA-512 nel tuo lab servono strumenti specializzati:
**CADO-NFS** (CPU) o il port GPU sperimentale apparso nel 2026. Non sono inclusi
nell'immagine per tenerla leggera; il punto qui è capire *il meccanismo e i
tempi*, non macinare numeri per ore.

---

## Bibliografia e fonti

### Crittografia e fattorizzazione classica

1. R. L. Rivest, A. Shamir, L. Adleman, *A Method for Obtaining Digital
   Signatures and Public-Key Cryptosystems*, Communications of the ACM 21(2),
   1978, pp. 120–126.
2. A. K. Lenstra, H. W. Lenstra Jr. (a cura di), *The Development of the Number
   Field Sieve*, Lecture Notes in Mathematics 1554, Springer, 1993.
3. T. Kleinjung et al., *Factorization of a 768-bit RSA modulus*, CRYPTO 2010,
   LNCS 6223, pp. 333–350. [ePrint 2010/006](https://eprint.iacr.org/2010/006).
   Fonte dell'ancora RSA-768 (circa 2000 anni su un singolo core).
4. Fattorizzazione di RSA-896 (19 settembre 2026) con un port GPU di CADO-NFS:
   [Integer factorization records](https://en.wikipedia.org/wiki/Integer_factorization_records)
   (Wikipedia). I dettagli sul costo (fino a 2048 GPU, circa 30 GPU-anni)
   provengono da fonti secondarie; la fonte primaria non è stata verificata.
5. C. Heinrichs, F. Januszewski, *CUDA-MPQS: A GPU-Resident Self-Initializing
   Quadratic Sieve, and the Factorization of RSA-155*,
   [arXiv:2610.07126](https://arxiv.org/abs/2610.07126), 2026. Codice:
   [github.com/drjanosch42/cuda-mpqs](https://github.com/drjanosch42/cuda-mpqs)
   (LGPL-3.0). È il crivello usato dalla variante GPU.

### Fattorizzazione quantistica

6. P. W. Shor, *Polynomial-Time Algorithms for Prime Factorization and Discrete
   Logarithms on a Quantum Computer*, SIAM Journal on Computing 26(5), 1997,
   pp. 1484–1509.
7. C. Gidney, M. Ekerå, *How to factor 2048 bit RSA integers in 8 hours using
   20 million noisy qubits*, Quantum 5, 433, 2021.
   [arXiv:1905.09749](https://arxiv.org/abs/1905.09749). Fonte del modello
   quantistico della demo.
8. C. Gidney, *How to factor 2048 bit RSA integers with less than a million
   noisy qubits*, [arXiv:2505.15917](https://arxiv.org/abs/2505.15917), 2025.

### Sistemi quantistici del catalogo

9. IQM Radiance 54 al CINECA:
   [annuncio dell'accordo, marzo 2025](https://www.businesswire.com/news/home/20250317715500/en/Cineca-to-House-Italys-Most-Powerful-Quantum-Computer-IQM-Radiance-54);
   [entrata in servizio](https://quantumcomputingreport.com/iqm-radiance-54-superconducting-quantum-computer-goes-live-at-cineca-in-italy/amp/)
   (Quantum Computing Report).
10. Quantinuum Helios: *Helios: A 98-qubit trapped-ion quantum computer*,
    [arXiv:2511.05465](https://arxiv.org/abs/2511.05465), 2025;
    [annuncio di Quantinuum](https://quantinuum.com/blog/introducing-helios-the-most-accurate-quantum-computer-in-the-world).
11. Google Willow:
    [scheda tecnica](https://quantumai.google/static/site-assets/downloads/willow-spec-sheet.pdf);
    [annuncio di Google](https://blog.google/technology/research/google-willow-quantum-chip/),
    dicembre 2024.
12. Pasqal, risultati del primo semestre 2026 (sistema da 140 qubit consegnato
    in Italia): [The Quantum Insider](https://thequantuminsider.com/2026/09/24/pasqal-first-half-2026-financial-results/).
13. IBM Heron e Condor:
    [panoramica di Tom's Hardware](https://www.tomshardware.com/tech-industry/quantum-computing/the-future-of-quantum-computing-the-tech-companies-and-roadmaps-that-map-out-a-coherent-quantum-future);
    [confronto dei benchmark dei produttori](https://postquantum.com/quantum-computing/quantum-computing-metrics-vendor-benchmarks/)
    (PostQuantum).

### Contromisure

14. NIST, *FIPS 203: Module-Lattice-Based Key-Encapsulation Mechanism
    Standard*, agosto 2024. Per approfondire la risposta allo scenario
    *harvest now, decrypt later*: la crittografia post-quantistica.

### Hardware classico del catalogo

15. Numero di core di AMD EPYC 9965 e AmpereOne A192-32X:
    [confronto di Phoronix](https://phoronix.com/review/amd-epyc-9965-ampereone);
    [pagina AMD EPYC](https://www.amd.com/en/products/processors/server/epyc/data-center-cloud-ai.html).
16. AMD Instinct MI300X:
    [scheda tecnica AMD](https://www.amd.com/content/dam/amd/en/documents/instinct-tech-docs/data-sheets/amd-instinct-mi300x-data-sheet.pdf).
17. Intel Gaudi 3 (128 GB):
    [articolo di TechRadar](https://www.techradar.com/pro/intel-has-a-new-rival-to-nvidias-uber-popular-h100-ai-gpu-meet-gaudi3-with-a-whopping-128gb-ram).
18. TOP500, [classifica di novembre 2026](https://top500.org/lists/top500/list/2026/11/)
    (68ª edizione). Fonte di posizione, core, Rmax e descrizione dei supercomputer.

### Distribuzione

19. RunPod, [Expose ports](https://docs.runpod.io/pods/configuration/expose-ports):
    formato dell'indirizzo del proxy, limite di 100 secondi, porte TCP.
20. GitHub, [Configuring a package's access control and visibility](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility).

### Crittanalisi con l'AI e P-256 (dicembre 2026)

21. Anthropic e OpenAI, *Joint statement on recent advances in cryptography*,
    5 dicembre 2026: [Anthropic](https://www.anthropic.com/news/joint-statement-cryptography),
    [OpenAI](https://openai.com/index/joint-statement-recent-advances-cryptography/).
22. B. Schneier, [*NSA Urging Rapid Transition to Post-Quantum Cryptography*](https://www.schneier.com/blog/archives/2026/12/nsa-urging-transition-to-post-quantum-cryptography.html),
    3 dicembre 2026 (aggiornamento in fondo al post).
23. Mozilla, [*Accelerating our post-quantum transition*](https://blog.mozilla.org/en/mozilla/post-quantum-transition/),
    3 dicembre 2026.
24. Google, [*Keeping HTTPS Connections Safe in Chrome*](https://blog.google/security/keeping-https-connections-safe-in-chrome/),
    3 dicembre 2026.
25. Microsoft, [*Post-quantum certificate changes coming to Microsoft Edge*](https://blogs.windows.com/msedgedev/2026/12/04/post-quantum-certificate-changes-coming-to-microsoft-edge/),
    4 dicembre 2026.
26. Microsoft Trusted Root Program, [annunci](https://github.com/TrustedRootProgram/Program-Requirements/blob/main/Announcements.md),
    voce del 4 dicembre 2026 sulla rimozione delle root ECDSA P-256.
27. NIST, [*Statement on Implications of Recent Research on Cryptographic Security*](https://www.nist.gov/pqc/nist-statement-implications-recent-research-cryptographic-security),
    3 dicembre 2026.
28. Cloudflare, [*Cloudflare will be fully post-quantum in 2027*](https://blog.cloudflare.com/project-quantum-leap/),
    3 dicembre 2026.
29. Let's Encrypt, [*Cryptographic Algorithm Plans and Recommendations*](https://letsencrypt.org/2026/12/03/crypto-algorithms.html),
    3 dicembre 2026.
30. Bitsight, [*No Fire Yet (as of This Writing), but Plenty of Smoke Around NIST's P-256 Elliptic Curve*](https://www.bitsight.com/blog/is-nist-p-256-elliptic-curve-broken),
    4 dicembre 2026.

Le voci 1, 2, 6 e 14 sono riferimenti bibliografici standard, citati senza
collegamento. I dati delle altre voci sono stati letti sulle pagine indicate il
7 dicembre 2026, quelli delle voci 21–30 il 9 dicembre 2026; core e memoria delle altre CPU e GPU provengono da tabelle di
benchmark e aggregatori di specifiche, non dalle schede dei produttori.

---

*Solo per scopi didattici e di ricerca su sistemi e chiavi di tua proprietà.*

# Settimana 3 · Giudice più robusto (persona A)

Il DSR della settimana 2 aveva due punti deboli dichiarati. SR₀ da formula assume Sharpe normali tra i trial, e con
strategie che vendono code è troppo basso. N, il numero di trial, va contato come trial indipendenti, non come
configurazioni provate. Questa settimana li affronta e aggiunge la PBO, il controllo non parametrico. Il codice è
in [`statarb/dsr.py`](../../../statarb/dsr.py) e [`statarb/pbo.py`](../../../statarb/pbo.py), i test in
[`tests/test_dsr.py`](../../../tests/test_dsr.py) e [`tests/test_pbo.py`](../../../tests/test_pbo.py), le
verifiche in [`notebooks/04_robust_judge.ipynb`](../../../notebooks/04_robust_judge.ipynb).

I trial veri del motore non ci sono ancora: tutto è verificato su trial sintetici, passati dal trial logger. Quando
arrivano basta `load_matrix()` sul log vero.

## Stato dei task

| # | Task (deck settimana 2, slide 9-10) | Stato |
|---|---|---|
| 0 | Volumi nell'export, per il modello di costo di C | Fatto: `dollar_volume.csv` in `data/engine/` |
| 1 | Soglia della fortuna dai dati (block bootstrap) | Fatto: `sr0_bootstrap` |
| 2 | N effettivo, tre stime, ONC come principale | Fatto: `n_eff_corr`, `n_eff_eigen`, `onc`, `dsr_clustered` |
| 3 | PBO con CSCV | Fatto: `pbo` |
| 4 | Grafico del DSR al crescere di N | Fatto: notebook 04, più l'istogramma degli Sharpe e il check settimanale |

Fatto quando (deck): sulle strategie finte il DSR boccia e la PBO viene circa 0,5, con test automatici. ✔

## 0 · Volumi per il motore

`dollar_volume.csv`: prezzo di chiusura × volume del giorno, in dollari, quindi non cambia con gli split. Stessa
forma degli altri file (4279 × 893). Copre il 96,3% dei giorni-titolo nell'indice: mancano le righe CRSP del
2006-2016, che non hanno volume. Mediana 137 M$ al giorno. Il volume del giorno t è sulla riga t: per un trade al
giorno t la media dei volumi (ADV) va calcolata fino a t-1, e la sceglie C nel modello di costo. Formato in
[`docs/engine_data.md`](../../../docs/engine_data.md).

## 1 · SR₀ dal block bootstrap

Si toglie la media a ogni trial (Sharpe vero zero per tutti) e si ricampionano blocchi di 20 giorni, le stesse
date per tutti i trial. Così restano la correlazione tra trial, le code e l'autocorrelazione dentro il blocco.
SR₀ è la media, sui ricampionamenti, dello Sharpe migliore.

| Scenario (100 trial, 5 anni, Sharpe annui) | Vero | Formula | Bootstrap |
|---|---|---|---|
| Rumore normale | 1,12 | 1,13 | 1,12 |
| Code grasse | 1,14 | 1,14 | 1,12 |
| Vende code | 1,45 | 1,18 (−19%) | 1,43 |

Il bootstrap chiude lo scarto del 22% visto nella settimana 2. C'è un vantaggio in più: con un trial davvero
buono, la V della formula è gonfiata dal trial stesso, mentre il bootstrap resta alla soglia del rumore. Con uno
Sharpe vero di 2,5 il DSR lo trova nel 93% dei casi contro l'89%. Falsi positivi sul rumore: sotto l'1% con
entrambe le soglie.

## 2 · N effettivo

Tre stime affiancate, come nella proposta:

- **ρ medio**: `ρ̄ + (1 − ρ̄) M`, eq. 9 dell'appendice A.3 del paper sul DSR.
- **Autovalori**: participation ratio `(Σλ)² / Σλ²` della matrice di correlazione.
- **ONC**: clustering dei trial quasi duplicati (López de Prado e Lewis, 2019; il paper non è in `source-paper/`),
  la stima principale.

| 100 trial | ρ medio | Autovalori | ONC |
|---|---|---|---|
| Griglia: 10 famiglie × 10 varianti | 92 | 12 | **10** |
| Rumore indipendente | 100 | 93 | 2-67, mediana 40 |

Sulla griglia, che è la forma dei trial veri, l'ONC trova esattamente le 10 famiglie, mentre il ρ medio quasi non
riduce N. Sul rumore indipendente l'ONC non ha struttura da trovare e il conteggio è instabile.

**Scelta importante.** Con N = cluster, V e lo Sharpe giudicato devono riferirsi agli stessi oggetti: un
rappresentante per cluster (portafoglio a varianza inversa dei suoi trial). `dsr_clustered` giudica il
rappresentante migliore contro tutti i rappresentanti. Con il trial singolo migliore contro i rappresentanti, sul
rumore il DSR dava il 13% di falsi positivi; con la scelta coerente, 0-2%.

## 3 · PBO

CSCV come nel paper (§2.3): 16 blocchi e 12.870 combinazioni. Il paper scrive 12.780, ma è un refuso. Per ogni
combinazione si sceglie il trial migliore in-sample e si guarda il suo rango fuori campione. La PBO è la quota di
casi in cui finisce sotto la mediana.

| Matrice | PBO media | Intervallo 5-95% |
|---|---|---|
| 100 trial di rumore | 0,51 | 0,27-0,75 |
| Un trial con Sharpe vero 2,5 | 0,05 | 0-0,20 |

Una sola matrice dà una PBO molto variabile, quindi va letta con la sua dispersione e accanto al DSR.

## 4 · DSR al crescere di N

Sulla griglia sintetica, la famiglia con Sharpe vero 2,5 passa con N da ONC o dagli autovalori (DSR 0,996 e 0,993)
e viene bocciata con il ρ medio o con il conteggio grezzo (0,84 e 0,82). Il verdetto dipende da N: per questo il
notebook mostra la curva con le tre stime segnate. Il DSR sui rendimenti settimanali (check di autocorrelazione,
Lo 2002) dà lo stesso verdetto su questi trial i.i.d.

## Aperto

- I trial veri di B e C: rifare il notebook 04 sul log vero.
- La lunghezza del blocco del bootstrap (20 giorni) va confrontata con il periodo di tenuta delle posizioni.
- Sui trial veri, il DSR per scenario di costo arriva nella settimana 5 (F4).

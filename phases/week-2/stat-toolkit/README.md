# Settimana 2 · Toolkit statistico (persona A)

Due blocchi di lavoro. Il primo prepara i dati per il motore C++, con l'holdout escluso dai file. Il secondo
costruisce gli strumenti per giudicare uno Sharpe ratio dopo tanti tentativi: PSR, SR₀ e DSR (Bailey e López de
Prado). Il codice è in [`statarb/export.py`](../../../statarb/export.py) e [`statarb/dsr.py`](../../../statarb/dsr.py),
i test in [`tests/test_dsr.py`](../../../tests/test_dsr.py), le verifiche in
[`notebooks/03_dsr_noise.ipynb`](../../../notebooks/03_dsr_noise.ipynb). Tutto è nel branch `feat/stat-toolkit`.

## Stato dei task

| # | Task | Stato |
|---|---|---|
| 1 | Export dati per il motore | Fatto: 7 CSV in `data/engine/`, formato in [`docs/engine_data.md`](../../../docs/engine_data.md) |
| 2 | Holdout fuori dai file | Fatto: l'export si ferma al 30/12/2022 e lo verifica con un `assert` |
| 3 | PSR con skew e kurtosi | Fatto: `psr` |
| 4 | SR₀ e DSR | Fatto: `sr0`, `dsr` |
| 5 | Check sull'esempio del paper | Fatto: tutti i numeri del paper sono test |
| 6 | Test su trial di rumore | Fatto: Monte Carlo nel notebook, più un test che passa dal trial logger |

## Dati per il motore

`uv run python -m statarb.export` scrive il campione di sviluppo, dal 2006-01-03 al 2022-12-30: 4279 giorni e
893 titoli, un CSV per campo.

| File | Contenuto |
|---|---|
| `returns.csv` | Rendimenti giornalieri totali, dividendi e split inclusi |
| `in_index.csv` | 1 se il titolo è nell'S&P 500 quel giorno |
| `no_trade.csv` | 1 nei giorni sospesi o senza scambi reali |
| `sector.csv` | ETF di settore del titolo, come posizione della colonna in `etf_returns.csv` |
| `spread.csv` | Spread bid-ask stimato (Abdi-Ranaldo) |
| `etf_returns.csv` | Rendimenti degli 11 ETF settoriali e di SPY |
| `rf.csv` | Tasso privo di rischio giornaliero |

Il formato è pensato per essere letto in C++ senza librerie: matrici date × titoli, i valori mancanti scritti
come `nan`. Va confermato con Lore, che scrive il motore.

- **Niente look-ahead**: settore e spread del giorno t usano dati fino a t-1.
- **Niente survivorship**: il giorno t si tratta solo chi è nell'indice quel giorno. La storia prima
  dell'ingresso serve solo a riempire le finestre mobili.
- **Holdout fuori dai file**: nessuna data dal 2023 in poi, e niente titoli che entrano nell'indice dopo il 2022,
  perché la loro storia anticiperebbe l'ingresso futuro.

## PSR, SR₀ e DSR in breve

- **PSR**: la probabilità che lo Sharpe vero superi una soglia. Tiene conto della lunghezza del campione e della
  forma dei rendimenti: skewness negativa e code grasse rendono lo stesso Sharpe meno credibile.
- **SR₀**: lo Sharpe che il migliore di N tentativi raggiunge per puro caso. Cresce con il numero di trial N e con
  la varianza V degli Sharpe tra i trial. Usa la formula di Gumbel verificata nella settimana 1.
- **DSR**: la PSR con soglia SR₀. Si accetta la strategia se il DSR è almeno 0,95.

Tutti gli Sharpe sono per periodo, cioè giornalieri e non annualizzati. La kurtosi è quella non in eccesso (3 per
una normale): con `scipy.stats.kurtosis` serve `fisher=False`.

## Verifica sull'esempio del paper

Una strategia con Sharpe annuo 2,5 su 5 anni di dati giornalieri, trovata dopo 100 trial, con skewness -3 e
kurtosi 10. I nostri numeri coincidono con quelli del paper:

| Grandezza | Paper | Nostro |
|---|---|---|
| Soglia SR₀ | 0,1132 al giorno (1,79 annuo) | 0,1132 |
| DSR con 100 trial | 0,900: bocciata | 0,9004 |
| DSR con 46 trial | 0,9505: accettata | 0,9505 |
| Trial massimi per restare sopra 0,95 | 46, oppure 88 con rendimenti normali | 46 e 88 |

## Test sui trial di rumore

In ogni simulazione si creano 100 trial di 5 anni, si sceglie quello con lo Sharpe migliore, come farebbe un
ricercatore, e si calcolano la sua PSR rispetto a zero e il suo DSR. Sono 2000 simulazioni per scenario.

| Scenario | Sharpe annuo del migliore | Soglia SR₀ annua | PSR ≥ 0,95 | DSR ≥ 0,95 |
|---|---|---|---|---|
| Rumore, rendimenti normali | 1,13 | 1,13 | 99,3% | 0,05% |
| Rumore, code grasse | 1,13 | 1,14 | 99,6% | 0% |
| Rumore, strategia che vende code | 1,43 | 1,17 | 98,6% | 0,9% |
| Un trial con Sharpe vero 2 | 2,02 | 1,24 | 100% | 53% |
| Un trial con Sharpe vero 2,5 | 2,49 | 1,29 | 100% | 87% |
| Un trial con Sharpe vero 3 | 2,99 | 1,36 | 100% | 99% |

- **Il problema**: nel puro rumore il migliore di 100 trial ha uno Sharpe annuo di circa 1,1, e la PSR da sola lo
  dichiara significativo nel 99% dei casi.
- **La correzione**: il DSR lo boccia quasi sempre, con meno dell'1% di falsi positivi contro un limite del 5%.
  Con rendimenti normali o a code grasse, SR₀ coincide con lo Sharpe medio del migliore trial di rumore (scarto
  sotto l'1%).
- **Il limite**: con una strategia che vende code (skewness intorno a -7) il migliore trial di rumore supera SR₀
  del 22%, perché la formula assume che gli Sharpe dei trial siano normali. Il DSR regge comunque grazie al
  termine con skewness e kurtosi. È un argomento a favore dello SR₀ empirico con block bootstrap.
- **La potenza**: un vantaggio reale viene trovato, ma serve che sia grande. Su 5 anni di dati, uno Sharpe vero di
  2 passa solo una volta su due.

## Correzione dei dati

Preparando l'export è emerso un bug della pipeline dati. Quando un titolo usciva dall'indice e rientrava anni
dopo, il primo rendimento della nuova storia veniva calcolato sull'ultimo prezzo dell'uscita precedente. Per
esempio GGP segnava +5374% in un giorno e TMUS +406%. Questi valori finivano nelle finestre mobili e nel calcolo
del settore. Ora una serie si interrompe dopo un buco di oltre un mese: i buchi veri nei dati durano al massimo
22 giorni, quelli tra due periodi nell'indice almeno 125.

Il QA controlla ora anche le righe fuori dall'indice. Ne restano 9 sopra il 40%, tutte movimenti reali (per
esempio AMD +52% nell'aprile 2016, PENN -45% nel marzo 2020). I numeri del QA sui giorni nell'indice non cambiano.

## Aperto

- **Formato dei file**: da confermare con Lore prima che il motore lo legga.
- **Prossime settimane del toolkit** (W3-W4 nella presentazione): SR₀ empirico con block bootstrap, N effettivo
  dei trial e PBO.
- **Confronto con il paper**: i nostri dati partono dal 2006, quindi il confronto con Avellaneda-Lee (campione
  1997-2007) si sovrappone solo per il 2007.

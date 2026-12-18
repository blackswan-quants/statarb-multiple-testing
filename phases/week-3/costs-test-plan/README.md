# Settimana 3 · Costi e piano dei test (persona C)

Il netto della settimana 2 pagava solo mezzo spread. Questa settimana il costo diventa quello del brief: mezzo
spread più un impatto che cresce con la dimensione dell'ordine rispetto ai volumi, calibrato come in Almgren e
Chriss (2000). Gli altri scenari di costo diventano stress test fuori da N, e l'elenco delle configurazioni per
M2 è pronto da concordare. Il codice è in [`statarb/costs.py`](../../../statarb/costs.py) (nuovo),
[`portfolio.py`](../../../statarb/portfolio.py), [`baseline.py`](../../../statarb/baseline.py) e
[`grid.py`](../../../statarb/grid.py); i test in [`tests/test_costs.py`](../../../tests/test_costs.py),
[`test_portfolio.py`](../../../tests/test_portfolio.py) e [`test_grid.py`](../../../tests/test_grid.py). Il metodo
è in [`docs/costs.md`](../../../docs/costs.md), la griglia in [`docs/grid.md`](../../../docs/grid.md).

## Stato dei task

| # | Task (deck settimana 2, slide 9-10) | Stato |
|---|---|---|
| 1 | Costo di ogni trade: metà dello spread stimato | Fatto nella settimana 2, ora dentro `costs.daily_costs` |
| 2 | Impatto sul prezzo (Almgren-Chriss) | Fatto, con la calibrazione del paper |
| 3 | Tre scenari di costo come stress test | Fatto: impatto × 0,5 / 1 / 2 (slide 37), più 5/10/20 bps del paper |
| 4 | Elenco delle configurazioni per M2 | Proposta pronta: N = 78, impronta `23e8c926398e…`. Da concordare e marcare |

Fatto quando (deck): baseline ETF con e senza costi nel trial logger, elenco M2 pronto. **Manca un passo**: il
trial della baseline col nuovo costo va registrato dopo il commit, altrimenti è `dirty`. Nel log c'è ancora solo
quello del 6/12, col costo della settimana 2.

## 0 · Volumi

`dollar_volume.csv` non era nella mia copia di `data/engine/`, né nella cartella dati (versione del 25/11,
senza CSV del motore). L'ho ricostruito in locale con la formula di `export.py` (chiusura × volume) da
`processed/prices.parquet`, che la correzione dei rendimenti (PR #8) non tocca: 4279 × 893, copertura 96,3% dei
giorni-titolo nell'indice, mediana 137 M$, come nel README di Ema. Impronta SHA-256 (primi 12 caratteri):
`1f2fe5079f17`, da confrontare con la sua.

## 1-2 · Il modello di costo

PnL e costi sono rendimenti su un capitale di riferimento 1. Una posizione vale `lam` = 0,02 del capitale, cioè
`q = lam × capitale` dollari; `p = q / V` è la quota del volume giornaliero del titolo. Ogni trade paga, per
dollaro:

```
costo = s/2 + η × s × (p / 1%)
```

È l'equazione (13) di Almgren e Chriss: un ordine eseguito in un solo periodo costa `ε|X| + η X²/τ`, con ε =
mezzo spread e η dalla loro regola «per ogni 1% del volume giornaliero negoziato, un impatto pari allo spread»
(sezione 3.4). L'impatto permanente non compare: nel loro modello sposta solo i prezzi dei periodi successivi.

| Valore | Base | Da dove viene |
|---|---|---|
| ε | mezzo spread stimato | Almgren-Chriss, eq. 7 e sezione 3.4 |
| η | 1% del volume = uno spread | Almgren-Chriss, sezione 3.4; × 0,5 e × 2 dalla slide 37 del brief |
| Forma | lineare | Almgren-Chriss, eq. 7; concava (esponente 0,6, Almgren et al. 2005) come scenario |
| Volume | mediana giornaliera | **Da decidere.** Almgren-Chriss usano la mediana, il brief parla di ADV (la media) |
| Finestra del volume | 20 giorni fino a t-1 | **Non nei paper**, proposta di C |
| Capitale | 100 M$ | **Non nei paper**, proposta di C: trade mediano all'1,5% del volume, 99% sotto il 10% |
| Gamba ETF | 0 | **Da decidere.** Il brief dà il costo «per titolo e per giorno» (slide 38) e non parla della gamba ETF |
| Borrow fee | 0 | **Da decidere.** Il brief la chiede sugli short (slide 38) ma non dà un valore né dice se vale per gli ETF venduti come hedge |

Tutti i parametri stanno in `config["cost"]`, quindi nell'hash di ogni trial: tutti i trial pagano lo stesso
costo. Gamba ETF e borrow fee sono nel codice (`etf_bps`, `borrow_bps`) ma valgono 0 finché il team non
decide: il brief chiede la borrow fee senza un valore e non parla della gamba ETF.

**Due tempi a confronto** (slide 38). Con λ = 1e-6 per dollaro (il valore del paper), il tempo
caratteristico di esecuzione θ ha mediana 4,3 giorni sui trade con spread non nullo (p90 8,7). Il segnale
rientra in 6,3 giorni (mediana di 252/κ all'entrata) e la posizione dura in media 9,6 giorni. I due tempi sono
vicini: con questa calibrazione eseguire tutto alla chiusura di un giorno non è un'approssimazione innocua, e il
controllo `delay` = 1 conta.

## 3 · Scenari di costo sulla baseline ETF

Uno scenario è un'altra ipotesi di costo applicata **agli stessi trial**: stesse posizioni, stesso lordo,
netto diverso. Non è un'altra strategia, quindi non conta in N. La selezione si fa solo sul netto dello scenario
base; gli altri servono a vedere se la conclusione regge (brief, slide 29 e 38). Nella settimana 5 Ema calcola un
DSR per scenario.

Configurazione del paper, 2007-01-05 → 2022-12-30 (16 anni), Sharpe annualizzati senza tasso privo di rischio.
I numeri della settimana 2 (lordo, 5/10/20 bps, mezzo spread) escono identici.

| Famiglia | Scenario | Sharpe | t |
|---|---|---|---|
| | Lordo | 0,76 | 2,67 |
| Costo fisso del paper | 5 bps per trade (Avellaneda-Lee) | 0,22 | 0,85 |
| | 10 bps per trade | −0,33 | −1,27 |
| | 20 bps per trade | −1,41 | −3,99 |
| Impatto (slide 37) | mezzo spread, impatto × 0 (netto della settimana 2) | −1,87 | −4,51 |
| | impatto × 0,5 | −6,83 | −5,54 |
| | **base, impatto × 1** | **−9,95** | −5,60 |
| | impatto × 2 | −12,43 | −5,62 |
| | base con impatto concavo (0,6) | −8,32 | −5,57 |
| Scala alternativa | impatto su σ (0,1 σ all'1% del volume) | −6,13 | −5,51 |

Costo della base: 9171 trade l'anno, mezzo spread 24 bps per trade (44% del capitale l'anno), impatto 101 bps
per trade (185% l'anno).

**Perché l'impatto pesa così tanto.** La regola del paper è calibrata su uno spread quotato (1/8 $ su 50 $, 25
bps). Il nostro è stimato giorno per giorno dalle barre giornaliere ed è rumoroso in tutte e due le direzioni.
Vale zero nel 45% dei trade, che così non pagano né spread né impatto; ha una coda lunga (mediana 24 bps, media
48, p90 122) che la regola lineare moltiplica per la quota del volume. Il trade mediano paga 16 bps di impatto,
quello medio 101; il 10% dei trade più costosi paga il 60% dell'impatto totale. Con la scala su σ, misurata
meglio, il trade medio paga 40 bps.

Capacità, Sharpe netto al variare del capitale di riferimento:

| Capitale | Trade mediano, % del volume | Base | Base, impatto concavo |
|---|---|---|---|
| 10 M$ | 0,15 | −2,97 | −3,68 |
| 30 M$ | 0,44 | −5,03 | −5,28 |
| 100 M$ | 1,47 | −9,95 | −8,32 |
| 300 M$ | 4,42 | −13,16 | −11,92 |
| 1 B$ | 14,7 | −13,63 | −14,83 |

**Come leggerlo.** Il lordo vale circa 7 bps per dollaro negoziato (12,8% l'anno su 183 volte il capitale
negoziato): è il pareggio a ~7 bps della settimana 2. Solo il costo fisso del paper senza impatto lascia un netto
positivo (0,22, non significativo). In ogni scenario con lo spread stimato o con l'impatto il netto è negativo, e
la scelta della calibrazione cambia di quanto, non il segno. Con queste soglie la strategia gira troppo per i
suoi costi. Il controllo vero arriva dalla griglia, ma senza aggiungere configurazioni dopo aver visto questi
numeri: le soglie larghe, che negoziano meno, sono già nella proposta.

## 4 · Griglia per M2

Proposta in [`docs/grid.md`](../../../docs/grid.md), generata da `uv run python -m statarb.grid`.

| Asse | Livelli | Origine |
|---|---|---|
| Fattori | ETF; PCA con soglia Marchenko-Pastur; due stadi (ETF poi PCA dei residui, soglia MP) | brief, slide 45 |
| Finestra e filtro κ | 60 e 100 giorni, ognuna col filtro del paper e col filtro calibrato sul rumore (passa il 5% delle finestre di puro rumore: b < 0,718 a 60 giorni, b < 0,826 a 100) | finestre e filtro: report C settimana 2; soglia a 100 e incrocio con tutti gli assi: proposta di C |
| Soglie | paper (1,25 / 1,25 / 0,75 / 0,50), strette (1,0 / 1,0 / 0,5 / 0,25), larghe (1,5 / 1,5 / 1,0 / 0,75) | bozza C settimana 2 |
| Centratura di m | sì, no | bozza C settimana 2 |

Il prodotto degli assi dà 72 trial. A questi si aggiungono 6 trial alla configurazione del paper, tutti
proposta di C: le due PCA del paper (15 fattori, 55% di varianza) per la replica, e l'ablation (z-score del
residuo; «reversione nuda» = rendimento del residuo su 5 giorni standardizzato, definizione mia da confermare;
con ETF e con PCA-MP). **N = 78.** Fuori da N: scenari di costo, capitale, `delay` = 1, `lam`.

Il modello di costo sta nella config, quindi tutti gli hash sono cambiati: la configurazione del paper ha hash
`bd9ee994aaa4`, mentre il trial del 6/12 (`12e249dc7164`) resta nel log con il costo vecchio. I 24 trial ETF con
s-score OU girano già in Python (`grid.run_grid`); PCA-MP e le due PCA del paper richiedono il motore di Lore;
due stadi e i segnali dell'ablation non sono ancora implementati da nessuno.

## Da decidere con A e B

1. **Costo base per la selezione**: la calibrazione del paper (scala sullo spread) o la scala su σ? Il segno
   del netto non cambia; cambia di quanto, e la scala sullo spread dipende dalla coda di una stima rumorosa.
2. **Quattro valori che né i paper né il brief fissano.** Sharpe netto della base e del paper (5 bps) al
   variare di ciascuno, con gli altri fermi (`baseline.report_costs`, tabella «open decisions»):

   | Decisione | Oggi | Valori di prova → Sharpe base | → Sharpe a 5 bps |
   |---|---|---|---|
   | Capitale | 100 M$ | 10 M$ −2,97; 100 M$ −9,95; 1 B$ −13,63 | 0,22 (senza impatto non conta) |
   | Gamba ETF | 0 | 1 bps −9,98; 2 bps −10,02; 5 bps −10,13 | 0,16; 0,11; −0,06 |
   | Borrow fee | 0 | 25 bps −9,97; 50 −10,00; 100 −10,05 | 0,18; 0,15; 0,08 |
   | Volume | mediana | media −9,59 | 0,22 |

   Il capitale sposta la base, gamba ETF e borrow quasi solo lo scenario vicino a zero. Nessuna cambia il segno
   della base.
3. **Scala dell'impatto**: regola del paper sullo spread (base) o proposta di C su σ (0,1 σ all'1% del volume).
4. **Spread** (Ema): la stima Abdi-Ranaldo (45% di zeri, media 48 bps sui trade) è adatta a fare da scala
   dell'impatto? `docs/data_choices.md` la dà già come conservativa rispetto ai 2-10 bps quotati.
5. **Griglia**: assi, livelli, blocco extra e definizioni dell'ablation; data del congelamento e nome del tag.
6. **Contare N**: il trial del 6/12 (costo vecchio, `dirty`) conta? Teniamo «ultimo per hash»?
7. **DSR per scenario** (W5): il logger salva un solo netto. Si ricalcolano i netti degli scenari dalle
   posizioni (il run è deterministico) o si aggiunge una colonna di costo per scenario al parquet (schema 2)?
8. **Lore**: portare `costs.daily_costs` nel motore (i test in `tests/test_costs.py` danno i valori a mano);
   costo dell'hedge PCA (gli eigenportfolio sono titoli: stessi costi, oppure hedge solo su SPY come il paper);
   config del motore identica a `grid.py`, così gli hash coincidono.

Nota di metodo: il modello di costo è stato scelto prima di vedere i netti che produce, ma conoscendo i
risultati della settimana 2 (lordo 0,76, netto negativo con lo spread stimato).

## Aperto

- Registrare il trial della baseline dopo il commit (`uv run python -m statarb.baseline`).
- Dopo il tag M2: i 24 trial ETF in Python; riferimento Python del portafoglio da dare a Lore (posizioni e PnL
  giornaliero, con i costi).
- Segnali dell'ablation nel riferimento Python.

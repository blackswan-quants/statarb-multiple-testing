# Placebo design (research for #35)

Question: how to build "the same pipeline on permuted residuals" so that it gives a null distribution of
Sharpe ratios for the M2 configs, and how F4 reads it next to DSR and PBO. This note collects the evidence and
ends with a recommendation. The decision is still open (#35); whether placebo runs count as trials is
decided in "Which runs count as trials".

## 1. Where the residuals live in this codebase

- There is no single residual series. `engine/src/signals.cpp` (`compute_signals`) re-estimates the factor
  regression on every row t over days t-60 .. t-1 (`fit_stock`); for `pca_*` and `two_stage` the factors
  themselves are re-estimated every day (`eigenportfolio_factors`, `two_stage_factors`, 252-day correlation).
  The OU / zscore / naked score is computed from that window's residuals.
- The PnL is `held(i) * hedged_return(row, i)` (`engine/src/backtest.cpp`): the return on day t + delay of
  1 $ of stock hedged with the loadings of row t. Costs depend only on positions, spread, volume and the
  rolling volatility of `returns.csv`.
- So "permuting the residuals" can only be done in one of two places: on the **inputs** (`data/engine/*.csv`,
  then the unchanged engine re-estimates everything) or on the **outputs** (`hedged_return` against fixed
  positions inside the backtest).
- A run is `engine_run <folder> <flags> --out pnl.csv`, driven by `statarb.grid.cpp_engine(folder)`;
  `run_grid` also logs every run as a trial. The engine takes the data folder as an argument, so an
  input-level placebo needs **no C++ change**. There is no `statarb/engine.py`: the Python reference is
  `statarb/signals.py` + `statarb/portfolio.py`, ETF model only and slower, so it cannot serve the 9 configs.
- No masks can move: `in_index`, `no_trade`, NaN before listing / after delisting, `sector` (from t-1) and the
  XLRE / XLC launch NaNs are all tied to calendar dates (`docs/engine_data.md`).

## 2. What to permute, and what each scheme destroys or preserves

The A-L edge is negative serial dependence of the residual increments (mean reversion of the cumulated
residual within ~30 days, the kappa filter). Lo and MacKinlay (1990) show that contrarian profits on a
cross-section split into (i) minus the own autocovariances, (ii) cross-autocovariances (lead-lag between
stocks) and (iii) the dispersion of mean returns [LM90]. A placebo must kill (i) and (ii) and should not
touch what is not the edge: the contemporaneous covariance (factor structure, PCA eigenvectors), the
volatility clustering, the missing-data pattern and the costs.

| Scheme | Destroys | Preserves | Fit for this placebo |
|---|---|---|---|
| **i.i.d. time shuffle per stock** (each stock's residuals permuted independently) | own and cross autocovariance, volatility clustering, contemporaneous cross-correlation of residuals | each stock's marginal distribution | Kills the edge, but also the cross-section (bad for `pca_*`, `two_stage`), and cannot respect the date masks without permuting only within each stock's valid days |
| **Synchronized time shuffle** (same date permutation for all columns, as Fama and French resample whole months across funds [FF10]) | own and cross autocovariance, volatility clustering, means stay | full contemporaneous covariance of the day | Ideal in theory, impossible here: index membership, listings and ETF launches move with the dates |
| **Block / stationary bootstrap** (Politis-Romano blocks, mean length 1/q) | dependence beyond the block length only | autocorrelation up to ~block length | **Not a placebo for mean reversion**: with blocks of 5-10 days it keeps most of the reversion the strategy trades. STW use q = 0.1 (mean block 10) and B = 500, and impose the null by recentering, not by destroying dependence [STW99, W00, PR94]. Use it for a confidence interval of the real SR, not as a placebo |
| **Cross-sectional shuffle** (stock i gets stock j's residual series) | the link between a residual and its stock (sector, spread, identity) | all time-series dynamics, mean reversion included | Not a placebo for mean reversion (the strategy would still earn). It is the analogue of the random-pairs bootstrap of Gatev et al., which tests "pairs vs generic reversal" (200 replications, random pairs earn slightly negative excess returns) [GGR06] |
| **Sign flips, one sign per day common to all columns** (r_it -> eta_t r_it, eta_t = +-1 i.i.d.) | every serial correlation of signed returns: own, cross, factor momentum; the means (drift -> 0) | \|r\| hence volatility clustering, the full contemporaneous covariance of each day, every NaN / mask / delisting date, spread and volume inputs | **Best fit**: kills (i)-(iii) and keeps everything else aligned with the calendar. A randomization test, exact under the hypothesis that the joint law is invariant to day-wise sign changes (symmetry) [LR05, ch. 15] |
| Sign flips per stock and day | serial correlation and the contemporaneous cross-correlation | \|r\| | Destroys the factor structure: residuals of the placebo would not look like residuals |

Notes on the sign-flip placebo:

- Why the expected gross PnL is exactly 0: positions on row t depend only on returns up to t-1, hence on
  eta_{<t}; eta_t is independent of them, so E[pos_t * eta_t * h_t] = 0 in the randomization distribution.
- Flip the **whole day** (stocks and ETFs, `returns.csv` and `etf_returns.csv`) rather than residuals only: it
  needs no decomposition model, keeps the betas (OLS of eta r_i on eta r_ETF gives the same slope up to the
  intercept) and the sector labels, and the PCA correlation matrices up to the window means. A residual-only
  flip (r~ = beta F + eta eps) is closer to the wording of the ticket but needs a reference regression
  (which window, which sector on which day), and the engine would re-estimate the betas anyway.
- Edge cases: a -100% delisting return becomes +100%, and a return above +100% becomes an impossible
  return below -100%. Both are rare and symmetric under the null; count them in the generator and assert
  the count is small.

## 3. Number of placebo runs and seeds

- Literature: BLL-style and STW bootstraps use B = 500 [STW99]; Gatev et al. 200 [GGR06]; Fama-French
  10,000 [FF10] (cheap statistics, not full backtests).
- Monte Carlo test theory (Dwass 1957, Barnard 1963; Dufour 2006): with B simulated statistics the test is
  **exact** at level alpha whenever alpha (B + 1) is an integer; B = 19 gives an exact 5% test, B = 99 an
  exact 5% / 1% test. A small B loses some power but not size [D06].
- p-value with randomly drawn permutations: p = (1 + #{SR*_b >= SR}) / (B + 1), never 0 [PS10].
- Cost here: one C++ run is ~6 minutes, single-threaded (no OpenMP in the engine), so runs parallelize across
  processes. 9 configs x 19 seeds = 171 runs = ~17 h on one core, ~2 h on 8 cores. 9 x 99 = 891 runs = ~11 h
  on 8 cores. Best config only, 99 seeds = ~1.2 h on 8 cores.

## 4. What result is expected, and how to read it next to DSR

- Gross Sharpe of the placebo: centred at 0 (exactly, see above), with standard deviation about
  1 / sqrt(T / 252) = 1 / sqrt(17) = 0.24 annualized if daily PnL were i.i.d.; the spread of the placebo
  shows how far fat tails and position overlap move it from that.
- The real gross Sharpe of the M2 configs is 0.53-0.94 (`docs/results.md`), i.e. 2-4 placebo standard
  deviations: the placebo should reject "no timing skill" on gross PnL, and the minimum attainable p
  (1/20 with B = 19, 1/100 with B = 99) caps how strongly.
- Net Sharpe of the placebo: about minus the cost drag, since turnover and holding periods stay similar. It
  shows what costs alone do to a strategy with no signal; the real net (-0.54 at best) should be compared to
  that, not to 0.
- Use the **same seeds for every config** so that each seed is one joint draw of the null across the grid.
  Then max over configs of SR*_b is the data-snooping-adjusted null of the best trial, in the spirit of
  White's Reality Check and Romano-Wolf [W00, H05, RW05]: p_max = (1 + #{max_k SR*_bk >= max_k SR_k}) / (B + 1).
- Next to DSR: DSR benchmarks the best SR against SR0 = sqrt(V[SR_n]) x E[max of N standard normals]
  (Gumbel approximation with N trials) and corrects for skew, kurtosis and T [BLdP14]. The placebo gives the
  same object empirically, under the strategy's own dependence and non-normality: the placebo distribution
  of max_k SR*_k is an empirical SR0. If the two agree, DSR's assumptions are harmless here; if the placebo
  max is much wider, DSR is too lenient. PBO is not affected by the placebo; running PBO on the placebo
  matrix should give values around 0.5 (no persistent winner), a sanity check of the PBO code.
- Reading for F4: gross placebo rejected and net DSR ~ 0 means "the mean reversion is real but does not pay
  the costs", which is the M2 story. Gross placebo not rejected would mean the gross edge itself is noise.

## 5. Recommendation for this codebase

1. **Scheme**: day-wise common sign flips of `returns.csv` and `etf_returns.csv` (all other engine inputs
   copied unchanged). The masks and costs stay aligned, the cross-section stays intact, the edge is
   destroyed, and the expected gross PnL is exactly 0.
2. **Where it runs**: on the inputs, with the C++ engine unchanged. A new `statarb/placebo.py` with `main()`
   writes `data/engine_placebo/seed_<s>/` (gitignored, never committed, no prices in the repo or the issue),
   runs `grid.cpp_engine(folder)` per config in a process pool, and saves the placebo PnL to parquet
   (`data/processed/placebo/`), outside `trials/` until "Which runs count as trials" decides. The Python
   engine is not an option (ETF only, slower).
3. **Runs**: all 9 M2 configs, the same seeds 1..19 for every config (exact 5% Monte Carlo test, ~2 h on 8
   cores); extend to 1..99 on the best config, or on all 9 overnight, if F4 needs p below 0.05.
4. **Outputs for F4**: per config, the placebo gross and net Sharpe distributions and p-values; the
   max-statistic p over the 9 configs; the placebo max next to DSR's SR0.
5. **Optional, cheaper complement** (needs a C++ change): a `--placebo-seed` flag in `backtest` that keeps
   the real positions and pairs them with `hedged_return` of sign-flipped days. Signals are computed once, so
   hundreds of placebos cost seconds each, and costs are identical to the real run. It tests "do positions
   predict their hedged return" rather than re-running the pipeline, so it is a complement, not the A4
   placebo.

## Sources

- [LM90] Lo, A. and MacKinlay, A. C. (1990), "When Are Contrarian Profits Due to Stock Market Overreaction?",
  *Review of Financial Studies* 3(2), 175-205. https://www.nber.org/papers/w2977
- [GGR06] Gatev, E., Goetzmann, W. and Rouwenhorst, K. G. (2006), "Pairs Trading: Performance of a
  Relative-Value Arbitrage Rule", *Review of Financial Studies* 19(3), 797-827, section on the bootstrap of
  random pairs (200 replications, Table 6). https://www.nber.org/papers/w7032
- [STW99] Sullivan, R., Timmermann, A. and White, H. (1999), "Data-Snooping, Technical Trading Rule
  Performance, and the Bootstrap", *Journal of Finance* 54(5), 1647-1691 (B = 500, stationary bootstrap
  q = 0.1, appendix C). https://www.fmg.ac.uk/publications/discussion-papers/data-snooping-technical-trading-rule-performance-and-bootstrap
- [BLL92] Brock, W., Lakonishok, J. and LeBaron, B. (1992), "Simple Technical Trading Rules and the Stochastic
  Properties of Stock Returns", *Journal of Finance* 47(5), 1731-1764 (bootstrap under random walk, AR(1),
  GARCH-M, EGARCH nulls). https://ideas.repec.org/a/bla/jfinan/v47y1992i5p1731-64.html
- [W00] White, H. (2000), "A Reality Check for Data Snooping", *Econometrica* 68(5), 1097-1126.
- [H05] Hansen, P. R. (2005), "A Test for Superior Predictive Ability", *Journal of Business & Economic
  Statistics* 23(4), 365-380.
- [RW05] Romano, J. and Wolf, M. (2005), "Stepwise Multiple Testing as Formalized Data Snooping",
  *Econometrica* 73(4), 1237-1282.
- [PR94] Politis, D. and Romano, J. (1994), "The Stationary Bootstrap", *Journal of the American Statistical
  Association* 89(428), 1303-1313.
- [FF10] Fama, E. and French, K. (2010), "Luck versus Skill in the Cross-Section of Mutual Fund Returns",
  *Journal of Finance* 65(5), 1915-1947 (months resampled jointly across funds, alpha set to 0).
- [KTWW06] Kosowski, R., Timmermann, A., Wermers, R. and White, H. (2006), "Can Mutual Fund Stars Really Pick
  Stocks? New Evidence from a Bootstrap Analysis", *Journal of Finance* 61(6), 2551-2595 (residual bootstrap
  under zero alpha). https://ideas.repec.org/a/bla/jfinan/v61y2006i6p2551-2595.html
- [D06] Dufour, J.-M. (2006), "Monte Carlo Tests with Nuisance Parameters: A General Approach to
  Finite-Sample Inference and Nonstandard Asymptotics", *Journal of Econometrics* 133(2), 443-477.
  https://www.jeanmariedufour.research.mcgill.ca/Dufour_2006_JE_MCT.pdf
- [PS10] Phipson, B. and Smyth, G. (2010), "Permutation P-values Should Never Be Zero", *Statistical
  Applications in Genetics and Molecular Biology* 9(1), art. 39. https://arxiv.org/abs/1603.05766
- [LR05] Lehmann, E. and Romano, J. (2005), *Testing Statistical Hypotheses*, 3rd ed., Springer, ch. 15
  (randomization hypothesis and randomization tests).
- [BLdP14] Bailey, D. and Lopez de Prado, M. (2014), "The Deflated Sharpe Ratio", *Journal of Portfolio
  Management* 40(5), 94-107 (`source-paper/main-papers/deflated-sharpe.pdf`).
- Avellaneda, M. and Lee, J.-H. (2010), "Statistical Arbitrage in the US Equities Market", *Quantitative
  Finance* 10(7): no placebo or permutation test in the paper (checked in `source-paper/main-papers/`).

Verification status: the GGR (200 random-pair bootstraps) and STW (B = 500, q = 0.1) figures were read in
the papers' text. The BLL null models come from the working paper abstract. The FF10, KTWW06, LR05 and
W00/H05/RW05 statements are the standard content of those papers but were not re-read for this note.

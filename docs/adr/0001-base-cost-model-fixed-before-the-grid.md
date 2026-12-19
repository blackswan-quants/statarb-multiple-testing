---
status: accepted
---

# Base cost model fixed before the grid

Selection uses PnL net of one cost model, `costs.BASE`, the same for every trial. Every value in it must be fixed
and committed before the grid is run, and chosen without looking at `costs.OPEN` or at any trial: a value picked
after seeing results is a hidden selection step that the effective number of trials does not count, and it can
change which config wins (high-turnover configs suffer more from impact).

## Decisions

| Parameter | Value | Status | Reason |
|---|---|---|---|
| `spread`, `impact`, `impact_eta`, `impact_exp` | Abdi-Ranaldo, in spread units, 1, 1 | Accepted | Calibration of Almgren and Chriss (2000), section 3.4 |
| `capital` | 100 M$ | Accepted | One value, not several: trials at several capitals would always select the smallest (lowest impact) and inflate the number of trials with no strategy alternative behind them. At 100 M$, 99% of the trades stay below 10% of the daily volume, the range of the Almgren-Chriss rule. Sensitivity goes in the capacity curve, outside N |
| `volume_days` | 20 | **Pending** | Not in the papers; one trading month |
| `volume` | median | Accepted | Almgren and Chriss calibrate on the median daily volume. The mean (ADV, as in the main presentation) is inflated by index rebalancing and expiry days, which understates participation and so impact |
| `etf_bps` | 0 | **Pending** | The main presentation prices stock trades only (slide 38) |
| `borrow_bps` | 0 | **Pending** | Slide 38 asks for a borrow fee on the shorts with no value; with 0, net equals gross on a day with no trades |

The rule is accepted. The pending values must still be settled by the team before M2, and `costs.BASE` updated
to match.

## Considered options

- **Several capitals as trials**: rejected, see `capital` above.
- **Choosing the open values from `costs.OPEN`**: rejected. `costs.OPEN` is for the report, after selection.

## Consequences

- Other cost models (`costs.SCENARIOS`, `costs.CAPITALS`, `costs.OPEN`) are cost scenarios: reporting only,
  never trials.
- Changing `costs.BASE` after the grid has run invalidates the selection: the whole grid must be rerun and both
  results reported.

# Weighted nearest correlation matrix

Choose fitted stock correlations $X_{i,j}$ to minimize the weighted Frobenius distance $t$ from the pairwise correlation estimates $A_{i,j}$, using the weight matrix with entries $W_{i,j}$. The fitted entries must form a symmetric positive semidefinite matrix with $X_{i,i}=1$ for every stock $i \in I$.

- Entry: `nearest-correlation-matrix/336d9788acac`; class: Statistics, finance and machine learning
- Level: Scenario. Instances are built from a simulated application, following its rules. Daily stock returns combine random market, sector and stock-specific shocks, and a third of the stocks, rounded down, start reporting late. Each pair's correlation is estimated over the days both stocks were observed, and each stock's confidence weight is the fraction of days it was observed.
- Reference: Higham (2002). [Computing the Nearest Correlation Matrix—A Problem from Finance](https://eprints.maths.manchester.ac.uk/232/1/paper3.pdf).
- Defined by: Higham (2002), [Computing the Nearest Correlation Matrix—A Problem from Finance](https://eprints.maths.manchester.ac.uk/232/1/paper3.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_stocks` | size | 52 | 10–1399 | Number of distinct stocks. The range extends to the published finance dimension. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 6,839 variables, and the median solve over 3 seeds takes 13.74 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_stocks=10` | 266 | 166 |
| 0.25 | `num_stocks=13` | 443 | 274 |
| 0.5 | `num_stocks=26` | 1,730 | 1,054 |
| 0.75 | `num_stocks=39` | 3,862 | 2,341 |
| 1 | `num_stocks=52` | 6,839 | 4,135 |
| 1.5 | `num_stocks=78` | 15,328 | 9,244 |
| 2 | `num_stocks=104` | 27,197 | 16,381 |
| 3 | `num_stocks=156` | 61,075 | 36,739 |
| 4 | `num_stocks=208` | 108,473 | 65,209 |
| 6 | `num_stocks=312` | 243,829 | 146,485 |
| 8 | `num_stocks=416` | 433,265 | 260,209 |
| 12 | `num_stocks=624` | 974,377 | 585,001 |
| 16 | `num_stocks=832` | 1,731,809 | 1,039,585 |
| 24 | `num_stocks=1248` | 3,895,633 | 2,338,129 |

## Generate instances

```bash
python library/generate.py nearest-correlation-matrix --seeds 1-10 --out instances/
python library/generate.py nearest-correlation-matrix --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.

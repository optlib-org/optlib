# Bond portfolio dedication with whole lots and transaction costs

Choose the number of whole lots $y_{i}$ to buy of each bond, the surplus $s_{t}$ to reinvest and the amount $b_{t}$ to borrow for one year. Minimize initial funding $v$ plus fixed trade charges $\sum_{i\in I} f z_{i}$ and fees proportional to face value $\sum_{i\in I} g x_{i}$. Each annual cash balance must cover the liability $L_{t}$ and repay the previous year's loan with interest.

- Entry: `bond-portfolio-dedication/27a2d410cb8d`; class: Statistics, finance and machine learning
- Level: Scenario. Instances are built from a simulated application, following its rules. Instances with at least ten bonds include the ten Danish issues, and every other bond gets a random coupon from 1% to 10% at the least represented maturities. Each bond pays coupons until it matures and then repays principal, its price discounts those payments on a shared yield curve plus a random premium, and annual liabilities follow the original schedule, then repeat with random variation of up to 8% after year ten.
- Reference: Consiglio, Nielsen, Zenios (2008). [DedicationMIP : Dedication model with tradeability constraints.](https://www.gams.com/latest/finlib_ml/libhtml/finlib_DedicationMIP.html).
- Defined by: Consiglio et al. (2008), [DedicationMIP : Dedication model with tradeability constraints.](https://www.gams.com/latest/finlib_ml/libhtml/finlib_DedicationMIP.html). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_bonds` | size | 75 | 2–200 | Number of available issues. The maturity and liability horizon grows with the market, reaching 30 years at 200 issues. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 287 variables, and the median solve over 3 seeds takes 10.61 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_bonds=9` | 47 | 28 |
| 0.25 | `num_bonds=19` | 93 | 56 |
| 0.5 | `num_bonds=38` | 176 | 107 |
| 0.75 | `num_bonds=56` | 230 | 143 |
| 1 | `num_bonds=75` | 287 | 181 |
| 1.5 | `num_bonds=112` | 398 | 255 |
| 2 | `num_bonds=150` | 512 | 331 |
| 3 | `num_bonds=225` | 737 | 481 |
| 4 | `num_bonds=300` | 962 | 631 |
| 6 | `num_bonds=450` | 1,412 | 931 |
| 8 | `num_bonds=600` | 1,862 | 1,231 |
| 12 | `num_bonds=900` | 2,762 | 1,831 |
| 16 | `num_bonds=1200` | 3,662 | 2,431 |

## Generate instances

```bash
python library/generate.py bond-portfolio-dedication --seeds 1-10 --out instances/
python library/generate.py bond-portfolio-dedication --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.

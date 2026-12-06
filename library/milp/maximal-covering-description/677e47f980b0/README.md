# Maximal covering location

Choose which candidate sites $j \in J$ to open ($x_{j}=1$), subject to a limit of $p$ open facilities. Customer $i \in I$ is covered ($y_{i}=1$) if at least one site in its coverage neighborhood $N_{i}$ opens. The objective maximizes total covered demand $\sum_{i \in I} d_{i} y_{i}$, counting each covered customer's demand $d_{i}$ once.

- Entry: `maximal-covering-description/677e47f980b0`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. Customers and 100 candidate sites are placed uniformly at random in a 30-by-30 square, and each customer has a random demand rounded to the nearest integer. One radius is drawn uniformly from the options for the given facility limit, and distances from each site decide which customers it covers.
- Reference: Cordeau, Furini, Ljubić (2019). [Benders decomposition for very large scale partial set covering and maximal covering location problems](https://transp-or.epfl.ch/zinal/2023/ivana/2019_EJOR_Benders_Decomposition.pdf).
- Defined by: Cordeau et al. (2019), [Benders decomposition for very large scale partial set covering and maximal covering location problems](https://transp-or.epfl.ch/zinal/2023/ivana/2019_EJOR_Benders_Decomposition.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `n_customers` | size | 2500 | 10–100000 | Number of distinct customer locations. The range includes all three sizes in that set and smaller instances. |
| `p` | other | 10 | fixed | Task parameter fixed at its supplied value (no validated range was declared) |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 2,600 variables, and the median solve over 3 seeds takes 13.58 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n_customers=312` | 412 | 624 |
| 0.25 | `n_customers=625` | 725 | 1,248 |
| 0.5 | `n_customers=1250` | 1,350 | 2,500 |
| 0.75 | `n_customers=1875` | 1,975 | 3,745 |
| 1 | `n_customers=2500` | 2,600 | 5,001 |
| 1.5 | `n_customers=3750` | 3,850 | 7,486 |
| 2 | `n_customers=5000` | 5,100 | 10,001 |
| 3 | `n_customers=7500` | 7,600 | 15,001 |
| 4 | `n_customers=10000` | 10,100 | 20,001 |
| 6 | `n_customers=15000` | 15,100 | 30,001 |
| 8 | `n_customers=20000` | 20,100 | 40,001 |
| 12 | `n_customers=30000` | 30,100 | 60,001 |
| 16 | `n_customers=40000` | 40,100 | 80,001 |
| 24 | `n_customers=60000` | 60,100 | 120,001 |
| 32 | `n_customers=80000` | 80,100 | 160,001 |
| 48 | `n_customers=120000` | 120,100 | 240,001 |
| 64 | `n_customers=160000` | 160,100 | 320,001 |
| 96 | `n_customers=240000` | 240,100 | 480,001 |
| 128 | `n_customers=320000` | 320,100 | 640,001 |

## Generate instances

```bash
python library/generate.py maximal-covering-description --seeds 1-10 --out instances/
python library/generate.py maximal-covering-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.

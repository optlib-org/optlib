# Controlled tabular adjustment for statistical disclosure control

The model chooses turnover increases $p_{i}$ and decreases $q_{i}$ to minimize the total weighted adjustment $\sum_{i\in I}w_{i}(p_{i}+q_{i})$. For each sensitive cell $s_{k}$, the binary decision $y_{k}$ selects an increase of at least $u_{k}$ or a decrease of at least $d_{k}$. Released values $a_{i}+p_{i}-q_{i}$ must lie between $L_{i}$ and $U_{i}$ and preserve consistency across geographic and industry totals.

- Entry: `cbs-cta/abfcd0074de8`; class: Statistics, finance and machine learning
- Level: Scenario. Instances are built from a simulated application, following its rules. The generator draws a geographic hierarchy with common industry categories and sets turnover from a random rank for each leaf area and each industry. The hierarchy and the industry categories decide which cells add up to each total, and each randomly chosen sensitive cell gets a protection amount based on its turnover.
- MIPLIB instance: [cbs-cta](https://miplib.zib.de/instance_details_cbs-cta.html)
- Defined by: González and Castro (2010), [A heuristic block coordinate descent approach for controlled tabular adjustment](https://www-eio.upc.edu/~jcastro/publications/reports/dr2010-06.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_expanded` | data | 2 | 2–3 | Maximum number of rows expanded at each branching subtable. |
| `mean_rows` | data | 4 | 4–320 | Mean number of geographic rows per subtable. Controls table shape at the chosen cell target. |
| `min_expanded` | data | 2 | 1–2 | Minimum number of rows expanded at each branching subtable. |
| `sensitivity_probability` | difficulty | 0.45 | 0.05–0.45 | Marginal probability that each published cell requires directional protection. Higher values protect more cells in expectation. |
| `target_cells` | size | 192 | 128–88000 | Approximate number of distinct published cells. Scales the industry classification at the chosen geographic resolution. |
| `tree_depth` | data | 2 | 1–8 | Maximum and attained number of parent-to-child subtable links from the root. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 480 variables, and the median solve over 3 seeds takes 29.4 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `target_cells=128` | 323 | 297 |
| 0.75 | `target_cells=144` | 361 | 328 |
| 1 | `target_cells=192` | 468 | 419 |
| 1.5 | `target_cells=288` | 685 | 600 |
| 2 | `target_cells=384` | 935 | 806 |
| 3 | `target_cells=576` | 1,442 | 1,229 |
| 4 | `target_cells=768` | 1,875 | 1,589 |
| 6 | `target_cells=1152` | 2,811 | 2,366 |
| 8 | `target_cells=1536` | 3,785 | 3,179 |
| 12 | `target_cells=2304` | 5,623 | 4,707 |
| 16 | `target_cells=3072` | 7,532 | 6,295 |
| 24 | `target_cells=4608` | 11,318 | 9,444 |
| 32 | `target_cells=6144` | 15,031 | 12,533 |
| 48 | `target_cells=9216` | 22,563 | 18,798 |
| 64 | `target_cells=12288` | 30,096 | 25,064 |
| 96 | `target_cells=18432` | 45,164 | 37,597 |
| 128 | `target_cells=24576` | 60,229 | 50,128 |
| 192 | `target_cells=36864` | 90,325 | 75,162 |
| 256 | `target_cells=49152` | 120,425 | 100,199 |
| 384 | `target_cells=73728` | 180,616 | 150,264 |
| 512 | `target_cells=98304` | 240,855 | 201,561 |
| 768 | `target_cells=147456` | 361,247 | 302,294 |

## Generate instances

```bash
python library/generate.py cbs-cta --seeds 1-10 --out instances/
python library/generate.py cbs-cta --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck inconclusive, structural fidelity 0.9686.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.

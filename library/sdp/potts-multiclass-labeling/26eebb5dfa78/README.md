# Semidefinite relaxation of multiclass image labelling with a Potts prior

The model chooses relaxed label indicators $Y_{0,a_{p,c}}$ for each pixel $p \in P$ and label $c \in C$. It minimizes squared feature mismatch costs $d_{p,c}$ plus a Potts penalty for disagreement between neighbouring pixels $(p,q) \in E$, weighted by $w_{p,q}$. A positive semidefinite matrix $Y$ links the indicators to pairwise label moments, and lifted constraints enforce the one-label-per-pixel condition.

- Entry: `potts-multiclass-labeling/26eebb5dfa78`; class: Statistics, finance and machine learning
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A randomly placed center sets the pattern of nested diamonds or curved texture bands. Noisy pixel values and fixed label prototypes give the squared-distance costs, and the grid dimensions and image type alone decide which pixels are neighbors and how much they pay for different labels.
- Reference: Keuchel, Schnorr, Schellewald, Cremers (2003). [Binary partitioning, perceptual grouping, and restoration with semidefinite programming](https://doi.org/10.1109/tpami.2003.1240111). IEEE Transactions on Pattern Analysis and Machine Intelligence 25, 1364–1379.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `pixel_budget` | size | 121 | 16–1369 | Target pixel count. The grid uses whole rows and columns. A budget of 1369 gives the 37×37 diamond grid, and 600 gives the 20×30 texture grid. |
| `texture` | data | False | fixed | False selects a noisy four-prototype grey diamond. True selects a three-prototype synthetic striped texture. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 117,855 variables, and the median solve over 3 seeds takes 10.79 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `pixel_budget=16` | 2,145 | 140 |
| 0.25 | `pixel_budget=30` | 5,151 | 224 |
| 0.5 | `pixel_budget=60` | 19,503 | 452 |
| 0.75 | `pixel_budget=91` | 52,975 | 760 |
| 1 | `pixel_budget=121` | 117,855 | 1,148 |
| 1.5 | `pixel_budget=182` | 229,503 | 1,616 |
| 2 | `pixel_budget=242` | 406,351 | 2,164 |
| 3 | `pixel_budget=363` | 1,044,735 | 3,500 |
| 4 | `pixel_budget=484` | 1,876,953 | 4,712 |
| 6 | `pixel_budget=726` | 3,659,865 | 6,608 |

## Generate instances

```bash
python library/generate.py potts-multiclass-labeling --seeds 1-10 --out instances/
python library/generate.py potts-multiclass-labeling --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.

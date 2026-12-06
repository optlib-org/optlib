# Free material optimization under two load cases

The design minimizes the larger of two compliances for a rectangle fixed at its four corners, subject to a material trace budget $\alpha$. The dual chooses load-weighted displacements $v_{\ell,d}$, a budget multiplier $\nu \ge 0$, and nonnegative load weights $\lambda_{\ell}$ that sum to at most one. In each element, a positive semidefinite matrix with entries $S_{e,i,j}$ couples the strains from both load cases.

- Entry: `multiload-free-material-optimization/152ec9e0a0cc`; class: Engineering and physical sciences
- Level: Scenario. Instances are built from a simulated application, following its rules. A 10-by-5 rectangle is meshed by shifting interior grid nodes at random and splitting randomly chosen cells into five quadrilaterals each. The four corners are fixed, separate unit loads pull down at the bottom midpoint and up at the top midpoint, and each element's geometry gives its integration weights and strain coefficients.
- Reference: Ben-Tal, Kočvara, Nemirovski, Zowe (1999). [Free Material Design via Semidefinite Programming: The Multiload Case with Contact Conditions](https://www2.isye.gatech.edu/~nemirovs/SIOPT_FMO_1999.pdf).
- Defined by: Ben-Tal et al. (1999), [Free Material Design via Semidefinite Programming: The Multiload Case with Contact Conditions](https://www2.isye.gatech.edu/~nemirovs/SIOPT_FMO_1999.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `target_elements` | size | 550 | 6–5000 | Target number of physical quadrilaterals. The construction gives M between target_elements − 3 and target_elements inclusive. It realizes 6, 624 and 4966 exactly at those settings. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 38,673 variables, and the median solve over 3 seeds takes 10.47 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `target_elements=69` | 4,673 | 4,358 |
| 0.25 | `target_elements=138` | 9,737 | 9,110 |
| 0.5 | `target_elements=275` | 19,153 | 17,954 |
| 0.75 | `target_elements=412` | 28,849 | 27,062 |
| 1 | `target_elements=550` | 38,673 | 36,302 |
| 1.5 | `target_elements=825` | 57,889 | 54,386 |
| 2 | `target_elements=1100` | 77,105 | 72,470 |
| 3 | `target_elements=1650` | 115,665 | 108,770 |
| 4 | `target_elements=2200` | 154,353 | 145,202 |
| 6 | `target_elements=3300` | 231,297 | 217,670 |
| 8 | `target_elements=4400` | 308,497 | 290,402 |
| 12 | `target_elements=6600` | 462,617 | 435,602 |

## Generate instances

```bash
python library/generate.py multiload-free-material-optimization --seeds 1-10 --out instances/
python library/generate.py multiload-free-material-optimization --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.

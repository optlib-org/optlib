# Integer least squares for satellite carrier phase ambiguities

For each double-differenced carrier phase ambiguity $i \in I$, choose a signed integer cycle count $a_{i}$ between $\underline{a}_{i}$ and $\bar{a}_{i}$. Minimize the sum of squared standardized residuals $\sum_{i \in I} y_{i}^{2}$, where the triangular covariance factor links the residuals to deviations from the real-valued estimates through $\sum_{j \in I,\, j \ge i} C_{i,j} y_{j} = a_{i} - h_{i}$.

- Entry: `gnss-integer-least-squares/db418e630610`; class: Engineering and physical sciences
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Each real-valued ambiguity estimate is normal with mean zero and standard deviation 100. The covariance is built directly from random matrix entries, with fixed or random diagonal weights in the cases that use them.
- Reference: Chang, Yang, Zhou (2005). [MLAMBDA: A modified LAMBDA method for integer least-squares estimation](https://www.cs.mcgill.ca/~chang/pub/MLAMBDA.pdf). Journal of Geodesy 79, 552–565.
- Defined by: Chang et al., [MLAMBDA: A modified LAMBDA method for integer least-squares estimation](https://www.cs.mcgill.ca/~chang/pub/MLAMBDA.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `case` | data | 8 | 1–8 | Selects the numbered covariance construction in Section 4. |
| `k` | difficulty | 20 | 5–20 | Base-two exponent of the spectral condition number in Case 8. Increasing k elongates the search ellipsoid. Applies only to Case 8. |
| `n` | size | 5 | 5–40 | Number of ambiguities for Cases 1–7. Case 8 is a separate fixed-dimension experiment with 20 ambiguities for every profile. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 40 variables, and the median solve over 3 seeds takes 12.51 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `n=5` | 40 | 20 |
| 1.5 | `n=8` | 40 | 20 |
| 2 | `n=10` | 40 | 20 |
| 3 | `n=15` | 40 | 20 |
| 4 | `n=20` | 40 | 20 |
| 6 | `n=30` | 40 | 20 |
| 8 | `n=40` | 40 | 20 |
| 12 | `n=60` | 40 | 20 |
| 16 | `n=80` | 40 | 20 |
| 24 | `n=120` | 40 | 20 |
| 32 | `n=160` | 40 | 20 |
| 48 | `n=240` | 40 | 20 |
| 64 | `n=320` | 40 | 20 |
| 96 | `n=480` | 40 | 20 |
| 128 | `n=640` | 40 | 20 |
| 192 | `n=960` | 40 | 20 |
| 256 | `n=1280` | 40 | 20 |
| 384 | `n=1920` | 40 | 20 |
| 512 | `n=2560` | 40 | 20 |
| 768 | `n=3840` | 40 | 20 |
| 1024 | `n=5120` | 40 | 20 |

## Generate instances

```bash
python library/generate.py gnss-integer-least-squares --seeds 1-10 --out instances/
python library/generate.py gnss-integer-least-squares --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 1, 'medium': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.

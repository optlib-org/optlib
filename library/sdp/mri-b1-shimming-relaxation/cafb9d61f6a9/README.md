# Transmit field shimming in magnetic resonance imaging

The semidefinite relaxation chooses a structured positive semidefinite matrix with entries $Y_{p,q}$ that represent how the transmit coils combine. It minimizes the largest absolute deviation $t$ of the squared transmit field magnitude from the common target $b^2$ over all pixels $i \in I$, while keeping the whole-load average specific absorption rate at or below $\rho$.

- Entry: `mri-b1-shimming-relaxation/cafb9d61f6a9`; class: Engineering and physical sciences
- Level: Scenario. Instances are built from a simulated application, following its rules. Head dimensions and coil calibrations are random, evenly spaced coils surround an elliptical slice, and each pixel's tissue follows from its radius. Coil distance, calibration and tissue give the magnetic and electric fields, from which follow the SAR matrix, the mean target magnitude under the reference phase ramp, and the SAR limit as a multiple of that ramp's absorption rate.
- Reference: Luo, Ma, So, Ye, Zhang (2010). [Semidefinite Relaxation of Quadratic Optimization Problems](https://www1.se.cuhk.edu.hk/~manchoso/papers/sdrapp-SPM.pdf).
- Defined by: Luo et al. (2010), [Semidefinite Relaxation of Quadratic Optimization Problems](https://www1.se.cuhk.edu.hk/~manchoso/papers/sdrapp-SPM.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_pixels` | size | 698 | 96–6144 | Number of head-slice samples. |
| `sar_multiplier` | difficulty | 0.65 | 0.5–1.5 | Average-SAR allowance relative to the reference phase ramp. Smaller values tighten the limit. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 466 variables, and the median solve over 3 seeds takes 10.65 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_pixels=96` | 137 | 265 |
| 0.25 | `num_pixels=174` | 211 | 459 |
| 0.5 | `num_pixels=349` | 301 | 855 |
| 0.75 | `num_pixels=524` | 407 | 1,259 |
| 1 | `num_pixels=698` | 466 | 1,637 |
| 1.5 | `num_pixels=1047` | 667 | 2,437 |
| 2 | `num_pixels=1396` | 821 | 3,213 |
| 3 | `num_pixels=2094` | 991 | 4,695 |
| 4 | `num_pixels=2792` | 1,276 | 6,235 |
| 6 | `num_pixels=4188` | 1,597 | 9,189 |
| 8 | `num_pixels=5584` | 1,954 | 12,161 |
| 12 | `num_pixels=8376` | 2,486 | 18,013 |
| 16 | `num_pixels=11168` | 3,082 | 23,897 |
| 24 | `num_pixels=16752` | 4,096 | 35,575 |

## Generate instances

```bash
python library/generate.py mri-b1-shimming-relaxation --seeds 1-10 --out instances/
python library/generate.py mri-b1-shimming-relaxation --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.

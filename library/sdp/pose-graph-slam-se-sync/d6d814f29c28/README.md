# Semidefinite relaxation of three-dimensional pose graph estimation

The model chooses entries $Z_{u,v}$ of a symmetric matrix whose blocks represent relaxed relative orientations between robot poses. It minimizes a linear cost with coefficients $Q_{u,v}$ that capture disagreement with measured rotations and displacements after translations are eliminated. The matrix must be positive semidefinite, and the three-by-three diagonal block for each pose $i \in V$ must equal the identity.

- Entry: `pose-graph-slam-se-sync/d6d814f29c28`; class: Engineering and physical sciences
- Level: Scenario. Instances are built from a simulated application, following its rules. A robot follows a winding path through a cubic lattice, facing its direction of travel. Every consecutive pair of poses is measured, other pairs one lattice step apart are chosen at random as loop closures, and each measurement adds Gaussian translation noise and Langevin rotation noise to the relative motion between the two poses.
- Reference: Rosen, Carlone, Bandeira, Leonard (2017). [SE-Sync: A Certifiably Correct Algorithm for Synchronization over the Special Euclidean Group](https://arxiv.org/pdf/1612.07386).
- Defined by: Rosen et al. (2017), [SE-Sync: A Certifiably Correct Algorithm for Synchronization over the Special Euclidean Group](https://arxiv.org/pdf/1612.07386). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `kappa` | difficulty | 16.67 | 0.5–64.0 | Common rotation concentration. Lower values yield more dispersed rotation measurements. |
| `p_LC` | difficulty | 0.1 | 0.0–1.0 | Probability that an eligible nonsequential pair supplies a loop closure. Increasing it adds expected cycle coupling. |
| `s` | size | 6 | 3–7 | Poses per lattice side. |
| `tau` | difficulty | 75.0 | 1.0–300.0 | Common translation precision in inverse square meters. Translation noise has RMS length √(3/τ) meters. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 210,276 variables, and the median solve over 3 seeds takes 5.8 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `s=3` | 3,321 | 162 |
| 0.75 | `s=4` | 18,528 | 384 |
| 1 | `s=6` | 210,276 | 1,296 |
| 1.5 | `s=9` | 2,392,578 | 4,374 |

## Generate instances

```bash
python library/generate.py pose-graph-slam-se-sync --seeds 1-10 --out instances/
python library/generate.py pose-graph-slam-se-sync --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.dat-s` (SDPA sparse). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.

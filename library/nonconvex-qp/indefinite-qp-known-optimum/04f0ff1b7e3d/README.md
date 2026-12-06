# Nonconvex quadratic programming with known global minima

Choose continuous coordinates $x_{j}$ to minimize a nonconvex quadratic objective subject to linear inequalities defining an affine image of a product of triangles. In the original coordinates, each triangle defines an independent two-variable problem. Combining their global minimizers gives a known global solution, and multiplying their local minimum counts gives the total number of local minima.

- Entry: `indefinite-qp-known-optimum/04f0ff1b7e3d`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The generator cycles through prescribed block types and draws the parameters of each triangle and its objective. A random invertible change of coordinates combines the blocks, and randomly weighted sums of existing inequalities are added, so the global minimizer follows from the block minimizers and the numbers of local minima multiply.
- Reference: Calamai, Vicente, Júdice (1993). [A new technique for generating quadratic programming test problems](https://link.springer.com/content/pdf/10.1007/BF01582148.pdf).
- Defined by: Calamai et al. (1993), [A new technique for generating quadratic programming test problems](https://link.springer.com/content/pdf/10.1007/BF01582148.pdf). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `composition` | data | 1 | 0–3 | 0 repeats concave, concave, bilinear. 1 uses only strictly concave blocks. 2 uses only bilinear blocks. 3 repeats indefinite nonbilinear, convex, concave, bilinear. Truncate each sequence at m. |
| `multimin_prefix` | difficulty | 12 | 0–12 | Concave blocks whose one-based index is within this prefix have three strict local minima each. Later concave blocks have one. |
| `num_blocks` | size | 5 | 1–96 | Number of independent two-variable problems. |
| `num_extra_rows` | data | 0 | 0–96 | Number of redundant inequalities included in the delivered representation. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 10 variables, and the median solve over 3 seeds takes 48.46 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_blocks=1` | 2 | 3 |
| 0.5 | `num_blocks=2` | 4 | 6 |
| 0.75 | `num_blocks=4` | 8 | 12 |
| 1 | `num_blocks=5` | 10 | 15 |
| 1.5 | `num_blocks=8` | 16 | 24 |
| 2 | `num_blocks=10` | 20 | 30 |
| 3 | `num_blocks=15` | 30 | 45 |
| 4 | `num_blocks=20` | 40 | 60 |
| 6 | `num_blocks=30` | 60 | 90 |
| 8 | `num_blocks=40` | 80 | 120 |
| 12 | `num_blocks=60` | 120 | 180 |
| 16 | `num_blocks=80` | 160 | 240 |
| 24 | `num_blocks=120` | 240 | 360 |
| 32 | `num_blocks=160` | 320 | 480 |
| 48 | `num_blocks=240` | 480 | 720 |
| 64 | `num_blocks=320` | 640 | 960 |
| 96 | `num_blocks=480` | 960 | 1,440 |
| 128 | `num_blocks=640` | 1,280 | 1,920 |
| 192 | `num_blocks=960` | 1,920 | 2,880 |
| 256 | `num_blocks=1280` | 2,560 | 3,840 |
| 384 | `num_blocks=1920` | 3,840 | 5,760 |

## Generate instances

```bash
python library/generate.py indefinite-qp-known-optimum --seeds 1-10 --out instances/
python library/generate.py indefinite-qp-known-optimum --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.

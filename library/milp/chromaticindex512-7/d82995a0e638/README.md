# Minimum edge coloring of chains of Petersen-like graphs

The assignment $x_{e,i}$ gives each edge $e \in E$ exactly one color $i \in K$ in a chain of Petersen-like graphs. The objective minimizes the number of enabled colors $\sum_{i \in K} c_i$. At each vertex $v \in V$, the incident edges $D_v$ must use distinct enabled colors.

- Entry: `chromaticindex512-7/d82995a0e638`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The number of blocks fixes the whole graph, a chain of prescribed Petersen-like blocks. Every instance has the same four available colors, and only the order of the constraints is random.
- MIPLIB instance: [chromaticindex512-7](https://miplib.zib.de/instance_details_chromaticindex512-7.html)
- Defined by: Bodic and Nemhauser (2014), [How important are branching decisions: fooling MIP solvers](https://optimization-online.org/wp-content/uploads/2014/04/4324.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_blocks` | size | 80 | 1–1024 | Number of Petersen-like blocks. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 5,760 variables, and the median solve over 3 seeds takes 16.86 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_blocks=10` | 720 | 659 |
| 0.25 | `num_blocks=20` | 1,440 | 1,319 |
| 0.5 | `num_blocks=40` | 2,880 | 2,639 |
| 0.75 | `num_blocks=60` | 4,320 | 3,959 |
| 1 | `num_blocks=80` | 5,760 | 5,279 |
| 1.5 | `num_blocks=120` | 8,640 | 7,919 |
| 2 | `num_blocks=160` | 11,520 | 10,559 |
| 3 | `num_blocks=240` | 17,280 | 15,839 |
| 4 | `num_blocks=320` | 23,040 | 21,119 |
| 6 | `num_blocks=480` | 34,560 | 31,679 |
| 8 | `num_blocks=640` | 46,080 | 42,239 |
| 12 | `num_blocks=960` | 69,120 | 63,359 |
| 16 | `num_blocks=1280` | 92,160 | 84,479 |
| 24 | `num_blocks=1920` | 138,240 | 126,719 |
| 32 | `num_blocks=2560` | 184,320 | 168,959 |
| 48 | `num_blocks=3840` | 276,480 | 253,439 |
| 64 | `num_blocks=5120` | 368,640 | 337,919 |

## Generate instances

```bash
python library/generate.py chromaticindex512-7 --seeds 1-10 --out instances/
python library/generate.py chromaticindex512-7 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity 0.9498.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.

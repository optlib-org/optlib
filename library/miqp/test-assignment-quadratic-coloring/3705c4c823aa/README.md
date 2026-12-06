# Exam variant assignment for classroom desks

Each desk $i \in D$ receives exactly one exam variant $v \in V$, with $x_{i,v}=1$ when that variant is assigned. The objective minimizes the sum of proximity penalties $w_{i,j}$ over pairs of desks $i,j \in D$ that receive the same variant.

- Entry: `test-assignment-quadratic-coloring/3705c4c823aa`; class: Covering, partitioning and assignment
- Level: Scenario. Instances are built from a simulated application, following its rules. Desks stand in rows with a wider aisle after every four columns, each shifted at random by up to eight centimeters in each direction. For a pair closer than five meters, the penalty for sharing an exam variant is proportional to the square of the shortfall below five meters; pairs at least five meters apart have no penalty.
- Reference: Duives, Lodi, Malaguti (2013). [Test-assignment: a quadratic coloring problem](https://research.utwente.nl/en/publications/2eb62275-3cbd-4d64-b2dd-c50cd17e41cd).
- Defined by: Duives et al. (2013), [Test-assignment: a quadratic coloring problem](https://research.utwente.nl/en/publications/2eb62275-3cbd-4d64-b2dd-c50cd17e41cd). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_desks` | size | 12 | 6–480 | Number of physical desks to place and assign in one classroom. |
| `num_variants` | difficulty | 3 | 2–8 | Number of labeled variants available at every desk. Fewer variants restrict the choices for avoiding nearby matches. Variants may go unused. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 36 variables, and the median solve over 3 seeds takes 18.98 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_desks=6` | 18 | 6 |
| 0.75 | `num_desks=9` | 27 | 9 |
| 1 | `num_desks=12` | 36 | 12 |
| 1.5 | `num_desks=18` | 54 | 18 |
| 2 | `num_desks=24` | 72 | 24 |
| 3 | `num_desks=36` | 108 | 36 |
| 4 | `num_desks=48` | 144 | 48 |
| 6 | `num_desks=72` | 216 | 72 |
| 8 | `num_desks=96` | 288 | 96 |
| 12 | `num_desks=144` | 432 | 144 |
| 16 | `num_desks=192` | 576 | 192 |
| 24 | `num_desks=288` | 864 | 288 |
| 32 | `num_desks=384` | 1,152 | 384 |
| 48 | `num_desks=576` | 1,728 | 576 |
| 64 | `num_desks=768` | 2,304 | 768 |
| 96 | `num_desks=1152` | 3,456 | 1,152 |
| 128 | `num_desks=1536` | 4,608 | 1,536 |
| 192 | `num_desks=2304` | 6,912 | 2,304 |
| 256 | `num_desks=3072` | 9,216 | 3,072 |
| 384 | `num_desks=4608` | 13,824 | 4,608 |
| 512 | `num_desks=6144` | 18,432 | 6,144 |
| 768 | `num_desks=9216` | 27,648 | 9,216 |
| 1024 | `num_desks=12288` | 36,864 | 12,288 |

## Generate instances

```bash
python library/generate.py test-assignment-quadratic-coloring --seeds 1-10 --out instances/
python library/generate.py test-assignment-quadratic-coloring --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.

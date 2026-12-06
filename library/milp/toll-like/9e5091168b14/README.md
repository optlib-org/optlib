# Minimum edge deletion for signed graph balance

Choose a binary color $s_{v}$ for each vertex $v \in V$ and a binary deletion decision $c_{e}$ for each edge $e \in E$ to minimize the number of deletions $\sum_{e \in E} c_{e}$. For each retained edge ($c_{e}=0$), the endpoint colors $s_{u_{e}}$ and $s_{v_{e}}$ must match if $a_{e}=1$ and differ if $a_{e}=-1$.

- Entry: `toll-like/9e5091168b14`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Vertices are split into nearly equal groups, and edges are sampled from pairs within a group and from pairs joining its first two vertices to the next group, wrapping around and favoring pairs that touch a designated vertex. The edge count follows the original instance's ratio of edges to vertices, capped at 4% density, and a fraction of edges taken from the original is chosen uniformly at random to be negative.
- MIPLIB instance: [toll-like](https://miplib.zib.de/instance_details_toll-like.html)
- Defined by: Hüffner et al. (2010), [Separator-Based Data Reduction for Signed Graph Balancing](https://hueffner.de/falk/separator-data-reduction-joco10.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_vertices` | size | 150 | 32–5432 | Number of vertices in the synthetic signed interaction network. The edge count grows with the vertex count subject to the density ceiling. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 597 variables, and the median solve over 3 seeds takes 10.94 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_vertices=32` | 51 | 38 |
| 0.25 | `num_vertices=38` | 66 | 56 |
| 0.5 | `num_vertices=75` | 186 | 222 |
| 0.75 | `num_vertices=112` | 360 | 496 |
| 1 | `num_vertices=150` | 597 | 894 |
| 1.5 | `num_vertices=225` | 955 | 1,460 |
| 2 | `num_vertices=300` | 1,273 | 1,946 |
| 3 | `num_vertices=450` | 1,910 | 2,920 |
| 4 | `num_vertices=600` | 2,547 | 3,894 |
| 6 | `num_vertices=900` | 3,821 | 5,842 |
| 8 | `num_vertices=1200` | 5,095 | 7,790 |
| 12 | `num_vertices=1800` | 7,642 | 11,684 |
| 16 | `num_vertices=2400` | 10,190 | 15,580 |
| 24 | `num_vertices=3600` | 15,285 | 23,370 |
| 32 | `num_vertices=4800` | 20,380 | 31,160 |
| 48 | `num_vertices=7200` | 30,570 | 46,740 |
| 64 | `num_vertices=9600` | 40,761 | 62,322 |
| 96 | `num_vertices=14400` | 61,141 | 93,482 |
| 128 | `num_vertices=19200` | 81,522 | 124,644 |
| 192 | `num_vertices=28800` | 122,283 | 186,966 |
| 256 | `num_vertices=38400` | 163,044 | 249,288 |
| 384 | `num_vertices=57600` | 244,566 | 373,932 |
| 512 | `num_vertices=76800` | 326,088 | 498,576 |

## Generate instances

```bash
python library/generate.py toll-like --seeds 1-10 --out instances/
python library/generate.py toll-like --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 1.0.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.

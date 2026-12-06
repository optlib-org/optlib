# Single-source fixed-charge network flow

Choose which directed arcs $a \in A$ to open ($y_a$) and how much flow $x_a$ to send on each to minimize total opening cost $\sum_{a \in A} f_a y_a$, with $c_a=0$. The root supplies $U$ units, each other terminal receives one net unit, and nonterminals conserve flow. The two directions of each edge open independently, and each satisfies $0 \le x_a \le U y_a$.

- Entry: `beasleyc3/a2f6959f983b`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. A random spanning tree connects all vertices, and extra edges are drawn uniformly from the remaining vertex pairs. Each edge has a random integer cost from 1 to 10, its opening cost in either direction, and the first of the randomly sampled terminals supplies one unit to each of the others.
- MIPLIB instance: [beasleyC3](https://miplib.zib.de/instance_details_beasleyC3.html)
- Defined by: Ortega and Wolsey (2000), [A branch-and-cut algorithm for the single commodity uncapacitated fixed charge network flow problem](https://research.dial.uclouvain.be/server/api/core/bitstreams/b5d07a41-c58b-4791-bfe4-12521cf1e1ce/content). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_nodes` | size | 336 | 24–4000 | Number of vertices in the underlying graph. Edge and terminal counts scale with it at the C3 proportions. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,680 variables, and the median solve over 3 seeds takes 20.76 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_nodes=42` | 208 | 146 |
| 0.25 | `num_nodes=84` | 420 | 294 |
| 0.5 | `num_nodes=168` | 840 | 588 |
| 0.75 | `num_nodes=252` | 1,260 | 882 |
| 1 | `num_nodes=336` | 1,680 | 1,176 |
| 1.5 | `num_nodes=504` | 2,520 | 1,764 |
| 2 | `num_nodes=672` | 3,360 | 2,352 |
| 3 | `num_nodes=1008` | 5,040 | 3,528 |
| 4 | `num_nodes=1344` | 6,720 | 4,704 |
| 6 | `num_nodes=2016` | 10,080 | 7,056 |
| 8 | `num_nodes=2688` | 13,440 | 9,408 |
| 12 | `num_nodes=4032` | 20,160 | 14,112 |
| 16 | `num_nodes=5376` | 26,880 | 18,816 |
| 24 | `num_nodes=8064` | 40,320 | 28,224 |
| 32 | `num_nodes=10752` | 53,760 | 37,632 |
| 48 | `num_nodes=16128` | 80,640 | 56,448 |
| 64 | `num_nodes=21504` | 107,520 | 75,264 |
| 96 | `num_nodes=32256` | 161,280 | 112,896 |
| 128 | `num_nodes=43008` | 215,040 | 150,528 |
| 192 | `num_nodes=64512` | 322,560 | 225,792 |

## Generate instances

```bash
python library/generate.py beasleyc3 --seeds 1-10 --out instances/
python library/generate.py beasleyc3 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'medium': 1, 'hard': 1}, crosscheck agree, structural fidelity 0.9993.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.

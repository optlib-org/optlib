# Singleton attractor of a Boolean network

Choose a binary state $x_{i}$ for each node $i \in N$ so that a simultaneous update leaves every state unchanged. Each state $x_{i}$ must equal the truth-table output $t_{i,a}$ for the input pattern $a \in A_{i}$ formed by its regulator states $x_{r_{i,j}}$. The objective is constant at zero, so every fixed point is optimal.

- Entry: `bnatt400/428b77cea55e`; class: Logic and puzzles
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Nodes are split into groups, and each node takes three regulators from its own group, or two from its own group and one from a neighboring group. Each node gets a random balanced truth table, with its outputs flipped together where needed so that one randomly chosen network state is a fixed point.
- MIPLIB instance: [bnatt400](https://miplib.zib.de/instance_details_bnatt400.html)
- Defined by: Moon et al. (2026), [A Bilevel Integer Programming Approach for the Synchronous Attractor Control Problem](https://arxiv.org/pdf/2604.01018). A definition of the problem class the instance belongs to.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `node_count` | size | 440 | 8–3200 | Number of interacting nodes. Each generated node has three regulators, so n nodes give n binary variables, 8n update rows and 32n nonzero matrix entries. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 440 variables, and the median solve over 3 seeds takes 10.91 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `node_count=55` | 55 | 440 |
| 0.25 | `node_count=110` | 110 | 880 |
| 0.5 | `node_count=220` | 220 | 1,760 |
| 0.75 | `node_count=330` | 330 | 2,640 |
| 1 | `node_count=440` | 440 | 3,520 |
| 1.5 | `node_count=660` | 660 | 5,280 |
| 2 | `node_count=880` | 880 | 7,040 |
| 3 | `node_count=1320` | 1,320 | 10,560 |
| 4 | `node_count=1760` | 1,760 | 14,080 |
| 6 | `node_count=2640` | 2,640 | 21,120 |
| 8 | `node_count=3520` | 3,520 | 28,160 |
| 12 | `node_count=5280` | 5,280 | 42,240 |
| 16 | `node_count=7040` | 7,040 | 56,320 |
| 24 | `node_count=10560` | 10,560 | 84,480 |
| 32 | `node_count=14080` | 14,080 | 112,640 |
| 48 | `node_count=21120` | 21,120 | 168,960 |
| 64 | `node_count=28160` | 28,160 | 225,280 |
| 96 | `node_count=42240` | 42,240 | 337,920 |
| 128 | `node_count=56320` | 56,320 | 450,560 |
| 192 | `node_count=84480` | 84,480 | 675,840 |
| 256 | `node_count=112640` | 112,640 | 901,120 |
| 384 | `node_count=168960` | 168,960 | 1,351,680 |
| 512 | `node_count=225280` | 225,280 | 1,802,240 |
| 768 | `node_count=337920` | 337,920 | 2,703,360 |

## Generate instances

```bash
python library/generate.py bnatt400 --seeds 1-10 --out instances/
python library/generate.py bnatt400 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'easy': 2}, crosscheck agree, structural fidelity 0.7913.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.

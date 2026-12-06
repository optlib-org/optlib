# Directed network diversion

Choose a cut separating source $s$ from sink $t$ in a directed grid network to minimize its total weight $\sum_{a \in A \setminus P} w_{a} x_{a}$. The cut must include the designated diversion arc $d$ and exclude all protected arcs in $P$. Restoring any single cut arc must reconnect $s$ to $t$, so restoring $d$ alone forces every surviving path from $s$ to $t$ through $d$.

- Entry: `netdiversion/0cf521346814`; class: Network design and telecommunications
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The network is a rectangular grid with arcs both ways between neighbors; the source connects to the west side and the east side to the sink, through protected arcs. The diversion arc is drawn uniformly from the interior arcs that direction and position allow, and each nonterminal arc has either unit weight or its own uniform random integer weight from 1 to 5.
- MIPLIB instance: [netdiversion](https://miplib.zib.de/instance_details_netdiversion.html)
- Defined by: Cullenbine, [Theoretical and Computational Advances for Open Pit Block Sequencing and Network Diversion](https://repository.mines.edu/server/api/core/bitstreams/afc2d714-d3ea-439f-b5a6-71859bbd2b50/content). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `target_cells` | size | 196 | 16–90000 | Target number of lattice vertices before adding terminals. Round up to a complete near-square rectangle as specified in step 1. The range includes the 100 by 100 grid scale. |
| `weighted` | data | True | fixed | Select Erken's weighted grid distribution when true and the unit-weight grid when false. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 1,711 variables, and the median solve over 3 seeds takes 91.33 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `target_cells=24` | 195 | 195 |
| 0.25 | `target_cells=49` | 416 | 416 |
| 0.5 | `target_cells=98` | 850 | 850 |
| 0.75 | `target_cells=147` | 1,355 | 1,355 |
| 1 | `target_cells=196` | 1,711 | 1,711 |
| 1.5 | `target_cells=294` | 2,685 | 2,685 |
| 2 | `target_cells=392` | 3,510 | 3,510 |
| 3 | `target_cells=588` | 5,303 | 5,303 |
| 4 | `target_cells=784` | 6,947 | 6,947 |
| 6 | `target_cells=1176` | 10,573 | 10,573 |
| 8 | `target_cells=1568` | 14,230 | 14,230 |
| 12 | `target_cells=2352` | 20,975 | 20,975 |
| 16 | `target_cells=3136` | 28,003 | 28,003 |
| 24 | `target_cells=4704` | 42,563 | 42,563 |
| 32 | `target_cells=6272` | 56,563 | 56,563 |
| 48 | `target_cells=9408` | 84,283 | 84,283 |
| 64 | `target_cells=12544` | 112,451 | 112,451 |
| 96 | `target_cells=18816` | 169,605 | 169,605 |
| 128 | `target_cells=25088` | 225,465 | 225,465 |
| 192 | `target_cells=37632` | 337,938 | 337,938 |
| 256 | `target_cells=50176` | 450,691 | 450,691 |
| 384 | `target_cells=75264` | 677,053 | 677,053 |
| 512 | `target_cells=100352` | 903,123 | 903,123 |

## Generate instances

```bash
python library/generate.py netdiversion --seeds 1-10 --out instances/
python library/generate.py netdiversion --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'unsolved': 2}, crosscheck inconclusive, structural fidelity 0.6599.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.

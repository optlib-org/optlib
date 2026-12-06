# Network community detection by modularity maximization

Binary membership decisions $x_{i,j}$ partition nodes $i \in I$ into communities using labels $j \in J$, some of which may go unused. The objective maximizes modularity by rewarding within-community edge weight above the degree-based expectation, as measured by $B_{i,h}$. A quadratic penalty weighted by $\gamma$ ensures that each node receives exactly one label at optimality.

- Entry: `modularity-community-detection-qubo/84523601f425`; class: Graph problems
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Nodes fall into nearly equal planted groups, and edges are drawn at random with separate probabilities within and across groups, calibrated to the average degree of the karate club network. The resulting graph gives the modularity matrix and the assignment penalty.
- Reference: Negre, Ushijima-Mwesigwa, Mniszewski (2020). [Detecting multiple communities using quantum annealing on the D-Wave system](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0227538&type=printable).
- Defined by: Negre et al. (2020), [Detecting multiple communities using quantum annealing on the D-Wave system](https://journals.plos.org/plosone/article/file?id=10.1371/journal.pone.0227538&type=printable). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `max_communities` | difficulty | 4 | 2–8 | Upper bound on occupied labels. Increasing it permits finer partitions and adds one membership bit per node for each additional label. |
| `mixing_ratio` | difficulty | 0.8 | 0.1–0.8 | Ratio of between-group to within-group friendship probability. Increasing it weakens the planted group signal at a fixed expected edge count. |
| `num_nodes` | size | 20 | 20–480 | Number of members in the synthetic social network. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 80 variables, and the median solve over 3 seeds takes 12.66 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_nodes=20` | 80 | 0 |
| 1.5 | `num_nodes=30` | 120 | 0 |
| 2 | `num_nodes=40` | 160 | 0 |
| 3 | `num_nodes=60` | 240 | 0 |
| 4 | `num_nodes=80` | 320 | 0 |
| 6 | `num_nodes=120` | 480 | 0 |
| 8 | `num_nodes=160` | 640 | 0 |
| 12 | `num_nodes=240` | 960 | 0 |
| 16 | `num_nodes=320` | 1,280 | 0 |
| 24 | `num_nodes=480` | 1,920 | 0 |
| 32 | `num_nodes=640` | 2,560 | 0 |
| 48 | `num_nodes=960` | 3,840 | 0 |
| 64 | `num_nodes=1280` | 5,120 | 0 |
| 96 | `num_nodes=1920` | 7,680 | 0 |
| 128 | `num_nodes=2560` | 10,240 | 0 |

## Generate instances

```bash
python library/generate.py modularity-community-detection-qubo --seeds 1-10 --out instances/
python library/generate.py modularity-community-detection-qubo --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-04.

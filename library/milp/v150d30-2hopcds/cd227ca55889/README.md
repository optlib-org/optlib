# Minimum relay selection for two-hop wireless communication

For each radio $k \in V$, choose whether it serves as a relay ($x_{k}=1$) and minimize the total number selected, $\sum_{k \in V} x_{k}$. Each radio pair $\{i,j\} \in E$ can communicate directly, and every other pair must have at least one selected relay among its common neighbors $N_{i} \cap N_{j}$.

- Entry: `v150d30-2hopcds/cd227ca55889`; class: Network design and telecommunications
- Level: Scenario. Instances are built from a simulated application, following its rules. Wireless nodes lie at random around four centers, and each pair is ranked by its distance-based signal loss plus a random loss shared by both directions. The lowest-loss pairs are linked first, and further links meet minimum neighbor counts and give every pair without a direct link a common neighbor that can relay for it.
- MIPLIB instance: [v150d30-2hopcds](https://miplib.zib.de/instance_details_v150d30-2hopcds.html)
- Defined by: Validi and Buchanan (2019), [The optimal design of low-latency virtual backbones](https://optimization-online.org/wp-content/uploads/2018/05/6639.pdf). The publication MIPLIB cites for this instance.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `link_density` | difficulty | 0.38 | 0.24–0.38 | Nominal fraction of usable direct links at up to 150 nodes, before coverage repairs. Higher values admit weaker radio links and give more pairs direct service. |
| `num_nodes` | size | 60 | 12–768 | Number of deployed radios. The range includes the 150-node reference. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 60 variables, and the median solve over 3 seeds takes 19.02 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_nodes=12` | 12 | 33 |
| 0.25 | `num_nodes=15` | 15 | 56 |
| 0.5 | `num_nodes=30` | 30 | 241 |
| 0.75 | `num_nodes=45` | 45 | 576 |
| 1 | `num_nodes=60` | 60 | 1,033 |
| 1.5 | `num_nodes=90` | 90 | 2,360 |
| 2 | `num_nodes=120` | 120 | 4,227 |
| 3 | `num_nodes=180` | 180 | 10,127 |
| 4 | `num_nodes=240` | 240 | 19,570 |
| 6 | `num_nodes=360` | 360 | 47,678 |
| 8 | `num_nodes=480` | 480 | 88,610 |
| 12 | `num_nodes=720` | 720 | 209,725 |
| 16 | `num_nodes=960` | 960 | 384,261 |
| 24 | `num_nodes=1440` | 1,440 | 896,454 |
| 32 | `num_nodes=1920` | 1,920 | 1,626,625 |
| 48 | `num_nodes=2880` | 2,880 | 3,746,531 |

## Generate instances

```bash
python library/generate.py v150d30-2hopcds --seeds 1-10 --out instances/
python library/generate.py v150d30-2hopcds --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity 0.9739.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.

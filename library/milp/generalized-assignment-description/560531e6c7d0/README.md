# Generalized assignment

Each job $j \in J$ must be assigned to exactly one agent $i \in I$, with $x_{i,j}=1$ when that agent performs the job. The objective is to minimize total assignment cost $\sum_{i \in I}\sum_{j \in J} c_{i,j}x_{i,j}$. Each assignment takes $a_{i,j}$ minutes, and each agent $i$ has at most $b_{i}$ minutes available.

- Entry: `generalized-assignment-description/560531e6c7d0`; class: Covering, partitioning and assignment
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. Every agent can take every job, and each pair's time and cost follow from random job operation counts, agent times per operation and agent rates per minute. Each agent's capacity is its round-robin workload plus a reserve, or its longest job plus the reserve when the round robin gives it no jobs.
- Reference: Chu, Beasley (1997). [A genetic algorithm for the generalised assignment problem](https://doi.org/10.1016/s0305-0548(96)00032-9). Computers &amp; Operations Research 24, 17–23.
- Defined by: Its own problem statement; no available source defines it.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_agents` | size | 8 | 2–64 | Number of agents available to perform jobs. |
| `num_jobs` | size | 40 | 4–320 | Number of indivisible jobs requiring assignment. |
| `reserve_percent` | difficulty | 10 | 0–50 | Percentage of extra capacity above each agent's baseline workload. Smaller values tighten the capacity inequalities. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 320 variables, and the median solve over 3 seeds takes 16.58 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_agents=2`, `num_jobs=5` | 10 | 7 |
| 0.25 | `num_agents=2`, `num_jobs=10` | 20 | 12 |
| 0.5 | `num_agents=4`, `num_jobs=20` | 80 | 24 |
| 0.75 | `num_agents=6`, `num_jobs=30` | 180 | 36 |
| 1 | `num_agents=8`, `num_jobs=40` | 320 | 48 |
| 1.5 | `num_agents=12`, `num_jobs=60` | 720 | 72 |
| 2 | `num_agents=16`, `num_jobs=80` | 1,280 | 96 |
| 3 | `num_agents=24`, `num_jobs=120` | 2,880 | 144 |
| 4 | `num_agents=32`, `num_jobs=160` | 5,120 | 192 |
| 6 | `num_agents=48`, `num_jobs=240` | 11,520 | 288 |
| 8 | `num_agents=64`, `num_jobs=320` | 20,480 | 384 |
| 12 | `num_agents=96`, `num_jobs=480` | 46,080 | 576 |
| 16 | `num_agents=128`, `num_jobs=640` | 81,920 | 768 |
| 24 | `num_agents=192`, `num_jobs=960` | 184,320 | 1,152 |
| 32 | `num_agents=256`, `num_jobs=1280` | 327,680 | 1,536 |

## Generate instances

```bash
python library/generate.py generalized-assignment-description --seeds 1-10 --out instances/
python library/generate.py generalized-assignment-description --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'easy': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-25.

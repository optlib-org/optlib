# Linear bilevel optimization with a duality gap penalty

The leader chooses allocations $x_{j}$ within linear limits, and the follower chooses activity levels $y_{k}$ to maximize reward within the remaining resource capacities. The model minimizes the leader’s cost plus a penalty on the follower’s duality gap, computed using feasible resource prices $u_{r}$. A sufficiently large penalty weight $\mu$ ensures an optimal follower response.

- Entry: `linear-bilevel-penalty-qp/020c98ba54ab`; class: Mathematical problem classes
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The coefficient matrices are built directly from resource intervals and randomly placed blocks of positive and negative coefficients. Capacities come from a planted leader choice, follower costs from resource prices and activity discounts, and the penalty weight is one plus the sum of the absolute leader costs on follower activities.
- Reference: Campêlo, Scheimberg (1998). [An analysis of the bilevel linear problem by a penalty approach](https://old.cos.ufrj.br/uploadfile/es47998.pdf).
- Defined by: Campêlo and Scheimberg (1998), [An analysis of the bilevel linear problem by a penalty approach](https://old.cos.ufrj.br/uploadfile/es47998.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `m_2` | size | 5 | 2–256 | Number of ordered follower resources. Each added resource also adds two follower activities. |
| `n_x` | size | 5 | 1–256 | Number of independent leader decisions that change follower capacities. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 22 variables, and the median solve over 3 seeds takes 40.98 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `m_2=2`, `n_x=1` | 9 | 10 |
| 0.5 | `m_2=2`, `n_x=2` | 10 | 11 |
| 0.75 | `m_2=4`, `n_x=4` | 18 | 19 |
| 1 | `m_2=5`, `n_x=5` | 22 | 23 |
| 1.5 | `m_2=8`, `n_x=8` | 34 | 35 |
| 2 | `m_2=10`, `n_x=10` | 42 | 43 |
| 3 | `m_2=15`, `n_x=15` | 62 | 63 |
| 4 | `m_2=20`, `n_x=20` | 82 | 83 |
| 6 | `m_2=30`, `n_x=30` | 122 | 123 |
| 8 | `m_2=40`, `n_x=40` | 162 | 163 |
| 12 | `m_2=60`, `n_x=60` | 242 | 243 |
| 16 | `m_2=80`, `n_x=80` | 322 | 323 |
| 24 | `m_2=120`, `n_x=120` | 482 | 483 |
| 32 | `m_2=160`, `n_x=160` | 642 | 643 |
| 48 | `m_2=240`, `n_x=240` | 962 | 963 |
| 64 | `m_2=320`, `n_x=320` | 1,282 | 1,283 |
| 96 | `m_2=480`, `n_x=480` | 1,922 | 1,923 |
| 128 | `m_2=640`, `n_x=640` | 2,562 | 2,563 |
| 192 | `m_2=960`, `n_x=960` | 3,842 | 3,843 |
| 256 | `m_2=1280`, `n_x=1280` | 5,122 | 5,123 |
| 384 | `m_2=1920`, `n_x=1920` | 7,682 | 7,683 |
| 512 | `m_2=2560`, `n_x=2560` | 10,242 | 10,243 |

## Generate instances

```bash
python library/generate.py linear-bilevel-penalty-qp --seeds 1-10 --out instances/
python library/generate.py linear-bilevel-penalty-qp --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'hard': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.

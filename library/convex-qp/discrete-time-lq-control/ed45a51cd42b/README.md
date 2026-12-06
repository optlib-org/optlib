# Finite-horizon discrete-time linear-quadratic optimal control

Choose an unrestricted scalar control $u_t$ on each interval $t \in T$ to minimize a weighted sum of squared controls $u_t^2$ and squared successor state components $y_{t+1,i}^2$. The two state components start at $y_{1,i}=s_i$ and evolve according to $y_{t+1,i}=\sum_{j\in I}A_{i,j}y_{t,j}+b_i u_t$.

- Entry: `discrete-time-lq-control/ed45a51cd42b`; class: Optimal control and PDE-constrained optimization
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The number of periods sets the horizon; its reciprocal is the step size in the transition equations, and half the step size scales the cost of each transition. The initial state (15, 5) and the cost weights are fixed, and nothing is random.
- Reference: Toint (1993). [DTOC3](https://bitbucket.org/optrove/sif/raw/master/DTOC3.SIF).
- Defined by: Toint (1993), [DTOC3](https://bitbucket.org/optrove/sif/raw/master/DTOC3.SIF). The instance submitter's own description or model of the problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `num_periods` | size | 200000 | 2–200000 | Number of state periods in the discretization. Each additional period introduces two state values, one control and two transition equations. |

No measured setting takes the solver 10 s on one thread, so the defaults are the slowest one: 599,999 variables, and the median solve over 3 seeds takes 3.93 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_periods=25000` | 74,999 | 49,998 |
| 0.25 | `num_periods=50000` | 149,999 | 99,998 |
| 0.5 | `num_periods=100000` | 299,999 | 199,998 |
| 0.75 | `num_periods=150000` | 449,999 | 299,998 |
| 1 | `num_periods=200000` | 599,999 | 399,998 |
| 1.5 | `num_periods=300000` | 899,999 | 599,998 |

## Generate instances

```bash
python library/generate.py discrete-time-lq-control --seeds 1-10 --out instances/
python library/generate.py discrete-time-lq-control --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.qps` (QPS). `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by COPT 8.0.6.
- Instance tiers {'medium': 2}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-26.

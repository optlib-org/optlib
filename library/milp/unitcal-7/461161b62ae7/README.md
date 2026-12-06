# California unit commitment with spinning reserve and power purchases

For each hour of the week, the operator chooses generator commitments $u_{i,t}$, output $p_{i,t}$, spinning reserve $r_{i,t}$ and power purchases $b_{j,t}$. The schedule minimizes operating costs $c_{i,t}$, ramping costs $a_{i,t}$, startup and shutdown costs $\sigma^{+}_{i}s_{i,t}+\sigma^{-}_{i}h_{i,t}$ and purchase costs $\pi_j b_{j,t}$. Output and purchases must exactly cover net load $d_t$, while online generators meet reserve requirement $q_t$ within capacity $M_i$, ramp limits $\rho^{+}_{i},\rho^{-}_{i}$ and minimum online and offline times $U_i,D_i$.

- Entry: `unitcal-7/461161b62ae7`; class: Energy and utilities
- Level: Synthetic. Instances are drawn from a random model or a mathematical construction. The same generators and purchase offers appear in all 168 hours, and larger fleets split four steam stations into machines with sampled cost curves. Random daily peaks and amplitudes shape demand to the published weekly minimum, maximum and energy total, and subtracting base supply and peak-shaving hydro leaves the hourly load to cover.
- MIPLIB instance: [unitcal_7](https://miplib.zib.de/instance_details_unitcal_7.html)
- Defined by: Johnson et al. (1996), [EQUITY AND EFFICIENCY OF UNIT COMMITMENT IN COMPETITIVE ELECTRICITY MARKETS](https://haas.berkeley.edu/wp-content/uploads/archive/pwp039.pdf). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `reserve_fraction` | difficulty | 0.01 | 0.01–0.04 | Residual spinning obligation as a fraction of hourly net load. Larger values require more online headroom. |
| `steam_units` | size | 4 | 4–32 | Total independently committable steam machines across the four retained gas-steam stations. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 6,216 variables, and the median solve over 3 seeds takes 29.06 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `steam_units=4` | 6,216 | 11,258 |
| 1.5 | `steam_units=6` | 8,568 | 15,626 |
| 2 | `steam_units=8` | 10,920 | 19,996 |
| 3 | `steam_units=12` | 15,624 | 28,734 |
| 4 | `steam_units=16` | 20,328 | 37,472 |
| 6 | `steam_units=24` | 29,736 | 54,948 |
| 8 | `steam_units=32` | 39,144 | 72,424 |
| 12 | `steam_units=48` | 57,960 | 107,376 |
| 16 | `steam_units=64` | 76,776 | 142,328 |
| 24 | `steam_units=96` | 114,408 | 212,232 |
| 32 | `steam_units=128` | 152,040 | 282,136 |
| 48 | `steam_units=192` | 227,304 | 421,944 |
| 64 | `steam_units=256` | 302,568 | 561,752 |

## Generate instances

```bash
python library/generate.py unitcal-7 --seeds 1-10 --out instances/
python library/generate.py unitcal-7 --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'medium': 1}, crosscheck agree, structural fidelity 0.8101.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-11-24.

# Ambulance location for maximum expected coverage

Choose how many ambulances $z_{j}$ to place at each station $j \in J$, subject to station capacities $c_{j}$ and fleet limit $r$, to maximize the expected annual number of urgent calls covered within the response time standard. At node $i \in I$ with annual demand $d_{i}$, the $k$th ambulance within reach adds $d_{i}(1-p)p^{k-1}$ expected covered calls because each ambulance is independently busy with probability $p$.

- Entry: `ambulance-maximum-expected-covering/c303fb207f54`; class: Location and layout
- Level: Scenario. Instances are built from a simulated application, following its rules. Candidate stations sit around town centers, most other demand nodes cluster near those centers, local populations are sampled, and each station has room for two to four ambulances at random. Expected annual urgent calls are 0.012 per resident, and each node is linked to every station that reaches it in time, delay before departure included, by local streets or random arterial approaches.
- Reference: Erkut, Ingolfsson, Erdoğan (2008). [Ambulance Location for Maximum Survival](https://repository.bilkent.edu.tr/bitstreams/222f95a8-1b06-4498-87cc-cd0fbaad25b1/download).
- Defined by: Erkut et al. (2008), [Ambulance Location for Maximum Survival](https://repository.bilkent.edu.tr/bitstreams/222f95a8-1b06-4498-87cc-cd0fbaad25b1/download). A document that states the same problem.

## Parameters

| Parameter | Role | Default | Range | Description |
| --- | --- | --- | --- | --- |
| `busy_fraction` | data | 0.25 | 0.1–0.6 | Common busy probability. Values through 0.5 cover the requested synthetic scenarios, and 0.6 includes the documented Edmonton experiment endpoint. |
| `coverage_time_standard` | difficulty | 9.8 | 8.0–10.0 | Total response allowance in minutes. A shorter allowance reduces the set of qualifying stations. |
| `fleet_limit` | difficulty | 10 | 1–32 | Available whole ambulances. Smaller values tighten the deployment budget. The budget may exceed the number of station bays. |
| `num_candidate_stations` | size | 32 | 2–160 | Number of station districts. The city grows by one candidate station and about 11 demand nodes per district. |
| `pretravel_delay` | data | 1.5 | 1.0–2.0 | Common pretravel delay in minutes, included once per response. |

The defaults are the smallest measured setting that the solver, on one thread, does not solve within 10 s: 3,632 variables, and the median solve over 3 seeds takes 13.04 s.

## Scale

`--scale FACTOR` multiplies the default of every size parameter by FACTOR, up to 1024; the result is rounded, kept at or above the parameter's minimum, and may exceed its declared maximum. Other parameters keep their defaults. Model sizes within the declared ranges, as medians over 2 seeds:

| Factor | Settings | Variables | Constraints |
| --- | --- | --- | --- |
| 0.125 | `num_candidate_stations=4` | 454 | 46 |
| 0.25 | `num_candidate_stations=8` | 908 | 91 |
| 0.5 | `num_candidate_stations=16` | 1,816 | 181 |
| 0.75 | `num_candidate_stations=24` | 2,724 | 271 |
| 1 | `num_candidate_stations=32` | 3,632 | 361 |
| 1.5 | `num_candidate_stations=48` | 5,448 | 541 |
| 2 | `num_candidate_stations=64` | 7,264 | 721 |
| 3 | `num_candidate_stations=96` | 10,896 | 1,081 |
| 4 | `num_candidate_stations=128` | 14,528 | 1,441 |
| 6 | `num_candidate_stations=192` | 21,792 | 2,161 |
| 8 | `num_candidate_stations=256` | 29,056 | 2,881 |
| 12 | `num_candidate_stations=384` | 43,584 | 4,321 |
| 16 | `num_candidate_stations=512` | 58,112 | 5,761 |
| 24 | `num_candidate_stations=768` | 87,168 | 8,641 |
| 32 | `num_candidate_stations=1024` | 116,224 | 11,521 |
| 48 | `num_candidate_stations=1536` | 174,336 | 17,281 |
| 64 | `num_candidate_stations=2048` | 232,448 | 23,041 |

## Generate instances

```bash
python library/generate.py ambulance-maximum-expected-covering --seeds 1-10 --out instances/
python library/generate.py ambulance-maximum-expected-covering --scale 4 --seeds 1-10 --out instances/
```

Each seed writes `data.json` (the instance data) and `model.mps`. `--set name=value` sets a parameter within its range. In a downloaded folder, run `python generate.py` with the same options.

## Validation

- Verified by SCIP 10.0.2.
- Instance tiers {'trivial': 1, 'easy': 1}, crosscheck agree, structural fidelity None.

## Provenance

- Written by gpt-6.2-astra with the OPTLIB workflow 0.1.0.
- Added 2026-12-03.

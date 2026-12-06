# Quadratic unconstrained binary optimization (QUBO)

The QUBO collection of [OPTLIB](../README.md). Each problem has a quadratic objective over binary variables, without
constraints. For each seed, a generator of this collection writes `data.json` (the instance data) and `model.qps` (the
model in QPS format: MPS with a QUADOBJ section that holds the lower triangle of the objective's quadratic matrix).

Each entry is a generator written and validated by the OPTLIB workflow, with its declared parameters, defaults that
give a small instance that is not quick to solve, and a scale that grows every size parameter together; its README
describes the problem, the parameters and the sizes along the scale, and its `citation.json` the paper that states the
model of a problem written from a description.

```bash
python library/generate.py --list
python library/generate.py flight-gate-assignment-qubo --describe
python library/generate.py flight-gate-assignment-qubo --scale 4 --seeds 1-20 --out instances/
```

An entry's level says how its instances are made ([levels](../README.md#levels)):

- Scenario: Instances are built from a simulated application, following its rules.
- Synthetic: Instances are drawn from a random model or a mathematical construction.
- Imitation: Instances copy the structure and statistics of an existing instance, or the problem has no available source.

| Entry | Problem | Class | Level | Parameters | Variables at the defaults | Agrees with an independent model | Fidelity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [flight-gate-assignment-qubo](flight-gate-assignment-qubo/ec64afaabce5/README.md) | Flight gate assignment to minimize passenger walking time | Transportation and routing | Scenario | 2 | 216 | – | – |
| [ising-spin-glass](ising-spin-glass/cdd7531c2451/README.md) | Ising spin glass ground state on a ring with power-law interactions | Engineering and physical sciences | Scenario | 2 | 1,536 | – | – |
| [ising-spin-glass-torus](ising-spin-glass-torus/de4db7a93ca9/README.md) | Ising spin glass ground state on a toroidal grid | Engineering and physical sciences | Synthetic | 1 | 729 | – | – |
| [max-2-sat-qubo](max-2-sat-qubo/a064de9a670b/README.md) | Maximum two-literal satisfiability | Logic and puzzles | Synthetic | 2 | 96 | – | – |
| [max-3-sat-qubo](max-3-sat-qubo/cc6b6748d1de/README.md) | Maximum satisfiability with three literals per clause | Logic and puzzles | Synthetic | 1 | 211 | – | – |
| [min-vertex-cover-qubo](min-vertex-cover-qubo/efc2b05d9166/README.md) | Minimum weight vertex cover | Graph problems | Synthetic | 5 | 104 | – | – |
| [modularity-community-detection-qubo](modularity-community-detection-qubo/84523601f425/README.md) | Network community detection by modularity maximization | Graph problems | Synthetic | 3 | – | – | – |
| [optimal-trading-trajectory-qubo](optimal-trading-trajectory-qubo/4bacb9fc7e6f/README.md) | Multi-period optimal trading trajectory | Statistics, finance and machine learning | Synthetic | 3 | 192 | – | – |
| [pmu-placement-dominating-set-qubo](pmu-placement-dominating-set-qubo/169d8c7f752c/README.md) | Optimal phasor measurement unit placement for full grid observability | Location and layout | Scenario | 1 | 110 | – | – |
| [qubo-billionnet-elloumi](qubo-billionnet-elloumi/3eb0a3108c9f/README.md) | Unconstrained binary quadratic maximization | Mathematical problem classes | Synthetic | 2 | 48 | – | – |
| [set-packing-qubo](set-packing-qubo/4353011126d1/README.md) | Weighted set packing with quadratic penalties | Covering, partitioning and assignment | Synthetic | 3 | 112 | – | – |
| [sports-break-minimization](sports-break-minimization/0212702e9871/README.md) | Break minimization in round-robin sports schedules | Scheduling and timetabling | Scenario | 1 | 231 | – | – |
| [sudoku-qubo](sudoku-qubo/1325f6ec4073/README.md) | Sudoku completion by unconstrained binary quadratic optimization | Logic and puzzles | Synthetic | 2 | 246 | – | – |
| [traffic-route-congestion-qubo](traffic-route-congestion-qubo/30e0d2eee938/README.md) | Traffic route assignment to minimize congestion | Transportation and routing | Scenario | 2 | 36 | – | – |

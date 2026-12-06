# Mixed-integer quadratic programming (MIQP)

The MIQP collection of [OPTLIB](../README.md). Each problem has a quadratic objective, convex or not, under linear
constraints, with some variables restricted to binary or integer values. For each seed, a generator of this collection
writes `data.json` (the instance data) and `model.qps` (the model in QPS format: MPS with a QUADOBJ section that holds
the lower triangle of the objective's quadratic matrix).

Each entry is a generator written and validated by the OPTLIB workflow, with its declared parameters, defaults that
give a small instance that is not quick to solve, and a scale that grows every size parameter together; its README
describes the problem, the parameters and the sizes along the scale, and its `citation.json` the paper that states the
model of a problem written from a description.

```bash
python library/generate.py --list
python library/generate.py balanced-academic-curriculum-squared --describe
python library/generate.py balanced-academic-curriculum-squared --scale 4 --seeds 1-20 --out instances/
```

An entry's level says how its instances are made ([levels](../README.md#levels)):

- Scenario: Instances are built from a simulated application, following its rules.
- Synthetic: Instances are drawn from a random model or a mathematical construction.
- Imitation: Instances copy the structure and statistics of an existing instance, or the problem has no available source.

| Entry | Problem | Class | Level | Parameters | Variables at the defaults | Agrees with an independent model | Fidelity |
| --- | --- | --- | --- | --- | --- | --- | --- |
| [balanced-academic-curriculum-squared](balanced-academic-curriculum-squared/695a36d818a8/README.md) | Balanced academic curriculum scheduling with squared load deviations | Scheduling and timetabling | Synthetic | 2 | 3,406 | – | – |
| [best-subset-selection](best-subset-selection/0302bcceca08/README.md) | Best subset selection in linear regression | Statistics, finance and machine learning | Synthetic | 6 | 30 | – | – |
| [binary-convex-qp-multiknapsack](binary-convex-qp-multiknapsack/c75cb7f6e5db/README.md) | Convex quadratic multidimensional knapsack | Packing, cutting and knapsack | Synthetic | 4 | 80 | – | – |
| [bipartite-crossing-minimization](bipartite-crossing-minimization/4950e0c8464e/README.md) | Two-layer bipartite crossing minimization | Graph problems | Synthetic | 2 | – | – | – |
| [cardinality-bqp](cardinality-bqp/d5811ce91c75/README.md) | Cardinality-constrained binary quadratic programming | Mathematical problem classes | Synthetic | 4 | 28 | – | – |
| [crossdock-door-assignment](crossdock-door-assignment/a51cc6e554cf/README.md) | Capacitated cross-dock door assignment | Location and layout | Synthetic | 2 | 156 | – | – |
| [crystal-lattice-atom-allocation](crystal-lattice-atom-allocation/ed3f8995827b/README.md) | Ion placement on a periodic lattice for crystal structure prediction | Engineering and physical sciences | withdrawn | 1 | 192 | – | – |
| [ev-charging-fixed-profile-scheduling](ev-charging-fixed-profile-scheduling/cb7f95619f47/README.md) | Electric vehicle charging with fixed profiles | Energy and utilities | Synthetic | 2 | 339 | – | – |
| [exam-timetabling-proximity](exam-timetabling-proximity/c9b9b627e6a2/README.md) | Uncapacitated examination timetabling with proximity costs | Scheduling and timetabling | Scenario | 2 | 700 | – | – |
| [gnss-integer-least-squares](gnss-integer-least-squares/db418e630610/README.md) | Integer least squares for satellite carrier phase ambiguities | Engineering and physical sciences | Synthetic | 3 | – | – | – |
| [hybrid-mpc-cart-pole-soft-walls](hybrid-mpc-cart-pole-soft-walls/c59b01a8524a/README.md) | Model predictive control of a cart-pole between two soft walls | Optimal control and PDE-constrained optimization | withdrawn | 6 | 664 | – | – |
| [mean-variance-portfolio-min-buy-in](mean-variance-portfolio-min-buy-in/719596436968/README.md) | Minimum-variance portfolio selection with buy-in and cardinality limits | Statistics, finance and machine learning | Synthetic | 3 | 192 | – | – |
| [min-k-partition](min-k-partition/9cde7bfb885f/README.md) | Minimum weight graph partition with a bounded number of parts | Graph problems | withdrawn | 2 | 72 | – | – |
| [neonatal-nurse-workload-balance](neonatal-nurse-workload-balance/550551634a63/README.md) | Balanced nurse-to-infant assignment in neonatal intensive care | Covering, partitioning and assignment | Synthetic | 1 | 698 | – | – |
| [number-partitioning-qubo](number-partitioning-qubo/afa30c320bef/README.md) | Number partitioning | Covering, partitioning and assignment | Synthetic | 2 | 64 | – | – |
| [quadratic-assignment](quadratic-assignment/f8c3797b801d/README.md) | Quadratic assignment with tree-structured facility flows | Covering, partitioning and assignment | Synthetic | 1 | 121 | – | – |
| [quadratic-knapsack](quadratic-knapsack/a4d7b3bf1fc8/README.md) | Binary quadratic knapsack | Packing, cutting and knapsack | Synthetic | 3 | 52 | – | – |
| [quadratic-shortest-path](quadratic-shortest-path/f20eca9cec9f/README.md) | Quadratic shortest path on a directed grid | Network design and telecommunications | Synthetic | 1 | 180 | – | – |
| [quadratic-stable-set](quadratic-stable-set/5974425e5d81/README.md) | Quadratic stable set | Graph problems | Synthetic | 3 | 48 | – | – |
| [qubo-beasley-cover](qubo-beasley-cover/0f1c064db52f/README.md) | Sparse binary quadratic maximization with nonempty selection | Mathematical problem classes | Imitation | 1 | 128 | – | – |
| [radio-link-frequency-assignment](radio-link-frequency-assignment/ed56afd6551d/README.md) | Duplex radio link frequency assignment | Network design and telecommunications | Scenario | 2 | 240 | – | – |
| [separable-quadratic-ufl](separable-quadratic-ufl/06f88b184a87/README.md) | Uncapacitated facility location with quadratic shipping costs | Location and layout | Synthetic | 2 | 1,160 | – | – |
| [single-row-facility-layout](single-row-facility-layout/633b640546ee/README.md) | Single-row facility layout | Location and layout | Scenario | 1 | 91 | – | – |
| [sparse-standard-quadratic-program](sparse-standard-quadratic-program/dec4822d4d02/README.md) | Cardinality-constrained standard quadratic programming | Mathematical problem classes | Synthetic | 4 | 68 | – | – |
| [test-assignment-coloring](test-assignment-coloring/54684c2b76a6/README.md) | Exam seating and variant assignment | Covering, partitioning and assignment | Scenario | 3 | 144 | – | – |
| [test-assignment-quadratic-coloring](test-assignment-quadratic-coloring/3705c4c823aa/README.md) | Exam variant assignment for classroom desks | Covering, partitioning and assignment | Scenario | 2 | 36 | – | – |
| [unit-commitment-quadratic-cost](unit-commitment-quadratic-cost/351721cc86ae/README.md) | Hydrothermal unit commitment with quadratic fuel costs | Energy and utilities | Synthetic | 3 | 2,136 | – | – |

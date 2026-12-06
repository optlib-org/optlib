---
name: machine-and-project-scheduling
description: Scheduling jobs or activities on machines or renewable resources - single, parallel, flow and job shop machines, sequence-dependent setups, resource-constrained project scheduling (single or multi-mode), cumulative scheduling, with makespan, completion-time or tardiness objectives.
---
Formulations (use what the task names; otherwise choose by size)
- Disjunctive big-M with start times S[j] and order binaries for pairs on the same machine:
  - S[j] >= S[i] + p[i] - M (1 - y[i,j]) and S[i] >= S[j] + p[j] - M y[i,j].
  - M is a valid horizon bound: the witness makespan or the sum of processing times, never a generic 1e6.
- Time-indexed: x[j,t] = 1 when j starts at t, with sum_t x[j,t] = 1.
  - A job started at t occupies periods t..t+p[j]-1. Capacity in period t: sum over j and starts tau in [t-p[j]+1, t] of r[j,k] x[j,tau] <= R[k].
  - Precedence: sum_t t x[j,t] >= sum_t t x[i,t] + p[i].
  - The LP is strong, but the size grows with the horizon, so keep processing times small (1-20) and the horizon tight.
- Sequence-dependent setups: immediate-successor binaries x[i,j] with a dummy start job, and C[j] >= C[i] + s[i,j] + p[j] - M (1 - x[i,j]). On parallel machines, add an assignment of jobs to machines.
- Multi-mode projects: x[j,m,t] with mode-dependent durations and resource use, plus non-renewable budgets.
- Objectives: Cmax >= C[j]; sum w[j] C[j]; tardiness T[j] >= C[j] - d[j], T[j] >= 0.

Data that keeps instances hard
- Processing times are heterogeneous (for example uniform 1-99 for big-M models, 1-10 for time-indexed). Avoid identical jobs and machines.
- Projects follow PSPLIB-style generation:
  - network complexity of 1.5-2 arcs per activity;
  - resource factor 0.5-1 (share of resources each activity uses);
  - low resource strength (0.1-0.5), meaning capacities close to peak demand.
- Due dates d[j] uniform in [P(1 - tau - R/2), P(1 - tau + R/2)], with P the total processing time, tardiness factor tau 0.2-0.8 and range R 0.2-1.
- Horizon equals the witness makespan plus 0-10%. A long horizon only inflates time-indexed models.

Planting a feasible solution
- Serial schedule generation: take activities in a random precedence-feasible priority order and start each at the earliest time that respects its predecessors and the remaining resource or machine capacity.
- The resulting schedule is the witness. Its makespan sets the horizon and every big-M.
- With setups, the order on each machine gives the successor variables.

Common mistakes
- A big-M or horizon that is too small cuts off the witness.
- Off-by-one occupation in time-indexed capacity rows.
- Confusing start and completion times in precedence and objective.
- Forgetting that setup times also separate a job from the dummy start when the task says so.

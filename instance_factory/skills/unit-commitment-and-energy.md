---
name: unit-commitment-and-energy
description: Scheduling generation and energy assets over time - thermal unit commitment and economic dispatch with minimum up and down times, ramping, startup costs and reserves, and related power system planning with storage, hydro or renewables.
---
Formulation
- Units g and periods t (hourly, 24-168 periods).
- Variables: status u[g,t], startup v[g,t] and shutdown w[g,t] binaries, with u[g,t] - u[g,t-1] = v[g,t] - w[g,t].
- Minimum up time: sum of v[g,tau] over tau in [t-UT+1, t] <= u[g,t]. Minimum down time: sum of w[g,tau] over tau in [t-DT+1, t] <= 1 - u[g,t]. Both are the tight forms.
- Initial status and the hours a unit has already been on or off carry over into the first periods.
- Output Pmin u <= p <= Pmax u.
- Ramping: p[t] - p[t-1] <= RU u[t-1] + SU v[t] and p[t-1] - p[t] <= RD u[t] + SD w[t].
- Balance: sum_g p[g,t] plus renewables, storage discharge minus charge, and imports equals demand[t]. A shortfall variable with a high penalty is used only when the task allows load shedding.
- Spinning reserve: sum_g (Pmax u - p) >= R[t].
- Costs:
  - no-load cost times u;
  - convex piecewise-linear energy cost through segment variables;
  - startup cost, optionally hot or cold depending on how long the unit was off.
- Storage: state of charge with efficiencies and energy and power limits.

Data that keeps instances hard
- 20-100 heterogeneous units with per-unit noise (identical units create symmetry):
  - base load: large, cheap energy, expensive startups, 8-24 hour up and down times;
  - mid-merit units;
  - flexible peakers: small, expensive, short minimum times.
- Demand with daily peaks (morning and evening) and a weekly pattern.
- Peak demand at 80-90% of fleet capacity and reserve at 5-10% of demand.
- Net load after variable renewables increases cycling and difficulty.

Planting a feasible solution
- Commit units in merit order each period until capacity covers demand plus reserve.
- Then extend on and off periods to satisfy minimum up and down times and initial conditions.
- Dispatch in merit order within ramp limits.
- Scale demand or ramp limits if the plan cannot follow the load. Equivalently, plant the commitment and dispatch first and derive demand from it.

Common mistakes
- Ignoring initial conditions in minimum up and down constraints.
- Ramp limits that cannot follow a demand jump (infeasible).
- A reserve requirement above total capacity.
- Mixing MW and MWh when periods are not one hour.

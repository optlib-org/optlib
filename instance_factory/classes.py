"""The classes the library lists its problems under: one set for every collection, by the application a problem
comes from or, for a problem studied without one, by its structure. Publishing asks the agent to place each entry in
one of them (``choose``); ``metadata.json`` keeps the class's id under ``problem_class``."""
from __future__ import annotations

import json
from pathlib import Path

from .llm import TruncatedOutput

# id: (name, what the class holds). The website's label map (web/lib/library.ts) lists the same names.
CLASSES = {
    "scheduling": ("Scheduling and timetabling",
                   "Jobs, shifts, courses, games, projects or observations placed in time on machines, staff, rooms or "
                   "other resources."),
    "transportation": ("Transportation and routing",
                       "Vehicle, ship, crew and driver routes and duties, tours, line planning and public transport "
                       "timetables."),
    "networks": ("Network design and telecommunications",
                 "Capacities, paths, flows and trees in communication, transport and supply networks, and the "
                 "frequencies and relays of wireless networks."),
    "location": ("Location and layout",
                 "Facilities, hubs, depots, booths, sensors or symbols placed among candidate sites, and the layout "
                 "of rooms, doors or machines."),
    "production": ("Production, supply chain and natural resources",
                   "Lot sizing, production and shipping plans, retail assortments, mining, forestry and land "
                   "conservation."),
    "energy": ("Energy and utilities",
               "Unit commitment, economic dispatch and power flow in electricity systems, and water supply."),
    "data": ("Statistics, finance and machine learning",
             "Portfolios, markets, regression, classification, embedding, image restoration and labelling, and "
             "statistical disclosure control."),
    "control": ("Optimal control and PDE-constrained optimization",
                "Control of dynamical systems and problems governed by partial differential equations, discretized in "
                "time or space."),
    "engineering": ("Engineering and physical sciences",
                    "Structural and material design, localization from distance measurements, pipe routing, "
                    "electronic structure and spin systems."),
    "packing": ("Packing, cutting and knapsack",
                "Items packed into bins, containers, strips or squares, stock cut into pieces, and knapsacks with "
                "linear or quadratic profits."),
    "covering": ("Covering, partitioning and assignment",
                 "Set covering, packing and partitioning, number partitioning, generalized and quadratic assignment, "
                 "and exchanges that match agents in cycles."),
    "graphs": ("Graph problems",
               "Colorings, cuts, bisections, partitions, stable sets, crossings and balance of graphs, and their "
               "relaxations."),
    "logic": ("Logic and puzzles",
              "Satisfiability, Boolean networks and puzzles such as peg solitaire and lights-out games."),
    "mathematical": ("Mathematical problem classes",
                     "Problems studied for their mathematical structure rather than an application: quadratic, "
                     "concave, bilinear, multiplicative and polynomial programs, equilibrium and bilevel programs, "
                     "binary quadratic programs, copositivity, and semidefinite programs built for their properties."),
}
ATTEMPTS = 3


def label(value) -> str | None:
    """The name of a class id; None for anything else."""
    return CLASSES[value][0] if value in CLASSES else None


def prompt(meta: dict, built: dict) -> str:
    """The question that places an entry in one class."""
    shown = {"title": built.get("title") or meta.get("title"), "summary": built.get("summary") or
             meta.get("formulation_summary") or meta.get("description"), "collection": meta.get("collection"),
             "defined_by": (meta.get("definition") or {}).get("title")}
    listed = "\n".join(f"- {key}: {name}. {held}" for key, (name, held) in CLASSES.items())
    return ("Place this optimization problem in the one class of the list below that a reader looking for it would "
            "open: the class of the application it comes from, or, for a problem studied without an application, "
            "the class of its structure. Return JSON {\"class\": one id of the list}.\nCLASSES:\n" + listed
            + "\nPROBLEM:\n" + json.dumps(shown, ensure_ascii=False))


def choose(entry: Path, client, *, attempts: int = ATTEMPTS) -> str:
    """Ask the agent for the entry's class and keep it in ``metadata.json``; returns its id."""
    from . import formulation, generic_prompts

    meta = json.loads((entry / "metadata.json").read_text())
    asked, feedback, answer = prompt(meta, formulation.current(entry) or {}), "", None
    for attempt in range(attempts):
        try:
            answer = client.call(f"class_{entry.parent.name[:80]}_{attempt}", generic_prompts.SYSTEM, asked + feedback)
        except TruncatedOutput:
            feedback = generic_prompts.COMPACT_RETRY
            continue
        chosen = answer.get("class") if isinstance(answer, dict) else None
        if chosen in CLASSES:
            meta["problem_class"] = chosen
            (entry / "metadata.json").write_text(json.dumps(meta, indent=2) + "\n")
            return chosen
        feedback = f"\nYOUR ANSWER {json.dumps(answer)[:300]} NAMES NO CLASS OF THE LIST: return one of its ids."
    raise ValueError(f"{entry.parent.name}: no class of the list after {attempts} answers")

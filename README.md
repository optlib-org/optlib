# OPTLIB

**[Website](https://optlib.org/)** · [Library](https://optlib.org/library/) · [Usage](https://optlib.org/usage/) · [Documentation](https://optlib.org/docs/)

OPTLIB is a library of generators that automatically produce realistic instances of real-world optimization problems.
The instances support the development and evaluation of optimization solvers and serve as benchmark datasets for AI
agents. Each generator is written by an AI workflow that studies the application underlying a problem, simulates that
application, and implements an instance generator. Every generator is validated before it is added to the library.

The library covers mixed-integer linear programming, convex and nonconvex quadratic optimization, mixed-integer
quadratic programming, quadratic unconstrained binary optimization and semidefinite optimization. OPTLIB is in beta.

## Generate instances

```bash
git clone https://github.com/optlib-org/optlib.git && cd optlib
pip install pyscipopt numpy
python library/generate.py --list
python library/generate.py air05 --describe
python library/generate.py air05 --scale 4 --seeds 1-10 --out instances/
python library/generate.py air05 --check instances/air05/seed_1 solution.json
```

The [Usage](https://optlib.org/usage/) page describes the options and the file formats, and each
problem's page in the [library](https://optlib.org/library/) presents its formulation and sources.

## Use OPTLIB from an AI agent

The agent skills in [skills/](skills/) let an AI coding agent use the library and run the workflow. In Claude Code:

```text
/plugin marketplace add optlib-org/optlib
/plugin install optlib@optlib
```

Agents that read the Agent Skills format, such as Codex, load the skills once the folders in `skills/` are copied to
`~/.agents/skills/`.

## Build a generator for a new problem

The AI workflow that wrote the library's generators can write one for a new problem, from a description, a paper or a
MIPLIB instance name. It runs on the user's machine with the user's model API, and the
[Documentation](https://optlib.org/docs/) describes how to install and run it. The model provider comes from the
environment variables that [.env.example](.env.example) lists, and a filled-in copy of that file named `.env` is loaded
into the shell before the run. From the command line:

```bash
set -a; . ./.env; set +a
python -m instance_factory run \
  --config configs/default.json \
  --problem-file configs/custom-problem.example.json \
  --run-dir runs/my-first-run
```

## Repository

| Path | Contents |
| --- | --- |
| [library/](library/README.md) | The problems, by collection, and `generate.py` |
| [skills/](skills/) | The agent skills |
| [instance_factory/](instance_factory/) | The workflow |
| [web/](web/) | The website and the web interface |
| [AGENT_FLOW.md](AGENT_FLOW.md), [EVALUATION.md](EVALUATION.md) | The workflow's stages, publishing, levels and evaluation |
| [PRODUCT.md](PRODUCT.md), [DEPLOYMENT.md](DEPLOYMENT.md) | The web service, its API, hosting and machine settings |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute a problem or a change, and how to run the tests |

## How to cite

[CITATION.cff](CITATION.cff) gives the reference, and GitHub's "Cite this repository" turns it into APA or BibTeX:

```bibtex
@software{optlib,
  author  = {Li, Hongpei and Xiong, Zikai},
  title   = {{OPTLIB}: A Library of Instance Generators for Real-World Optimization Problems},
  year    = {2026},
  version = {0.1.0-beta},
  url     = {https://optlib.org}
}
```

## License

The code is released under the [MIT License](LICENSE). The data and text of the library, which include the problem
statements, formulations, data rules, sources, metadata and documentation in `library/` and on the website, are
released under the [Creative Commons Attribution 4.0 International License](https://creativecommons.org/licenses/by/4.0/)
(CC BY 4.0), whose legal code is in [library/LICENSE](library/LICENSE). Copyright (c) 2026 Hongpei Li, Zikai Xiong.

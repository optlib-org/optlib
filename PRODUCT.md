# OPTLIB — the workflow and website

The OPTLIB workflow accepts a problem description, a MIPLIB identifier or a paper URL and builds a task-specific instance generator for one of the library's collections, which [`library/collections.json`](library/collections.json) defines: MILP (the default), convex QP, nonconvex QP, MIQP, QUBO and SDP. New problem families need no prior registration. The release number is in [`version.json`](version.json); the service reports it as its API version. The website presents the library and provides documentation, API provider settings, task submission, execution events, and artifact downloads.

The frontend is a standalone React/Vite application. GitHub Pages serves the public website and the library. The Python service runs the live workspace and runs computational work on the configured compute backend: local CPUs under a cap, or Slurm on a cluster. Neither the website nor the model API requires a particular AI vendor.

## Open the live application

After building the frontend, start the service from the repository on the machine that runs it:

```bash
bash scripts/start_product.sh --port 18765
```

The shortcut runs the Python environment `OPTLIB_ENVIRONMENT` names. Set `OPTLIB_PYTHON` to use another interpreter. Alternatively:

```bash
source "$OPTLIB_ENVIRONMENT/bin/activate"
python run.py serve --port 18765
```

The service binds to `127.0.0.1`. Its website pages and static assets are public to clients that can reach that local port. Live data and write operations require authentication. The server prints an access link that sets an HttpOnly session cookie and redirects to the homepage without retaining the token in the address bar. The local access token lives in the owner-readable `.factory/access-token` file.

To open the site from your computer, run `hostname -f` in the shell where the service is running. In a terminal on your computer, forward the port to that exact host:

```bash
ssh -N -L 18765:127.0.0.1:18765 <user>@<login-host>
```

Replace `<login-host>` with the hostname you read and `<user>` with your account on it. A load-balanced login address can otherwise connect the tunnel to a different node. Open the server's printed **http://127.0.0.1:18765/?access_token=…** link. VS Code Remote SSH users can instead forward port `18765` from their existing connection. Keep the server and tunnel running while using the live workspace.

The homepage at `/` presents the library's collections; `/library` lists its problems and each problem has its own page. `/docs` explains how to generate instances from the library, check solutions and run the workflow, starting with its Quick Start section; `/workflow` presents the workflow's stages, `/usage` the instance files, `/providers` the model providers, and `/workspace` the live workspace. Direct links and browser back/forward navigation work across these pages.

## Appearance and animation

Use the sun/moon control in the header to switch between light and dark appearances. The first visit follows your device theme; an explicit choice is remembered across routes and reloads. Decorative motion follows your device’s reduced-motion setting. The switch is also available on mobile.

The workflow page shows the library's air05 entry, an excerpt of its generator beside the binned nonzero pattern of its constraint matrix, and an example file of the workflow's run on air05 for each stage. The stage selector’s moving beam and transitions are decorative; they do not indicate a running job. See [design references and licenses](web/DESIGN.md) for the researched resources and implementation notes.

## Configure a model provider

Open **API providers** in the authenticated local website. Enter a display name, protocol, API base URL, model identifier, and API key. The model name is a free-text field; it is not restricted to a preset list.

| Protocol | Base URL examples | Request endpoint |
|---|---|---|
| `chat_completions` | `https://your-provider.example/v1` | `<base_url>/chat/completions` |
| `anthropic_messages` | `https://api.anthropic.com/v1` | `<base_url>/messages` |
| `openai_responses` | `https://api.openai.com/v1` | `<base_url>/responses` |
| `claude_code` | none | `claude -p` on the service host |
| `codex_cli` | none | `codex exec` on the service host |
| `chat_completions`, local server | `http://127.0.0.1:8000/v1` | `<base_url>/chat/completions` |

Use the API root, without the final `/chat/completions`, `/messages` or `/responses` path. Remote providers must use HTTPS. Local HTTP is supported for `localhost` and `127.0.0.1`; a local Chat Completions server can use `allow_no_auth: true` with an empty key. The selected server must be reachable from the host running OPTLIB, so a loopback URL refers to the cluster's login host when OPTLIB runs there.

The Chat Completions and Responses adapters can request JSON-object output with `json_mode` (`response_format` and `text.format`). Turn it off for endpoints that do not support it; the workflow still requires a JSON response. The native Anthropic adapter sends Messages requests and instructs the model to return JSON. On OpenAI's own API (and Azure OpenAI), Chat Completions requests cap output with `max_completion_tokens`, which OpenAI's reasoning models require; OpenAI models served only through the Responses API, such as the Codex models, need `openai_responses`. Responses requests are sent with `store: false`.

The implementation and repair calls can think before they answer. On a Chat Completions endpoint with a thinking switch, `options.thinking` (`"disabled"`) holds the switch's default and those calls turn it on. On any protocol, `options.effort` (`none`, `minimal`, `low`, `medium`, `high`, `xhigh` or `max`; each model accepts its own subset) makes those calls think at that effort: Anthropic Messages sends adaptive thinking (`thinking: {type: "adaptive"}`, `output_config.effort`; Claude 4.6 and later), Chat Completions sends `reasoning_effort`, and Responses sends `reasoning.effort`. A thinking call has a 65,536-token output limit that the reasoning shares with the answer. A response the provider declines (`refusal`) stops the run with that reason.

A provider whose API includes a web search names it in `search_endpoint`, an address on the base URL's scheme, host and port, since it receives the same key. `search_query_limit` is the number of characters a query holds there, from 16 to 4,096 (128 when unset). The endpoint takes a POST with the JSON body `{"query", "count"}` and bearer authentication, and returns `results`, each with `title`, `url`, `snippet` and `date`. Discovery then searches through it beside the keyless indexes; a provider without a `search_endpoint` uses the keyless indexes alone. The command-line protocols take neither setting.

`claude_code` and `codex_cli` use a Claude or ChatGPT subscription instead of an API key: each workflow call runs the vendor's command-line client once, under the login it has on the host running OPTLIB (run `claude` or `codex login` there first). They take a model and, optionally, `options.effort`, which these clients apply to every call; no base URL or key. Claude Code runs in print mode with its tools and customizations off, without saving the session, with the workflow's system prompt and `CLAUDE_CODE_MAX_OUTPUT_TOKENS` set to the call's limit. Codex runs `codex exec` in a read-only sandbox without user configuration or saved sessions, with the system prompt ahead of the task and its shell, apps and other agent tools off; only the research-plan call may search the web, and the workflow retrieves and records the sources it proposes. Both run in an empty directory with `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`, `OPENAI_API_KEY` and `CODEX_API_KEY` removed from the environment, so the subscription is what they use; `OPTLIB_API_KEY` is removed as well. When the subscription reaches its usage limit, the call waits and tries again every 15 minutes for up to 6 hours. `max_output_tokens` caps each stage's response between 256 and 32,768 tokens; choose a limit the selected model supports and enough space for a complete generator. Protocol compatibility does not guarantee that a model can complete the task.

Saved profiles are private files under `.factory/providers/` with mode `0600`. Provider lists and exported configuration contain settings and a `has_api_key` flag, never the key. The browser does not store keys in local storage. Each full workflow receives a private credential snapshot outside its output directory; credentials are excluded from downloadable bundles. Provider creation saves the configuration but does not make a billable connectivity test call.

### The default provider

The service's `default` provider, and the provider of every command run without `--credentials`, comes from environment variables of the shell that starts it. Each variable holds the setting of the same name in a JSON provider file:

| Variable | Setting | When unset |
|---|---|---|
| `OPTLIB_PROTOCOL` | `protocol` | `chat_completions` |
| `OPTLIB_BASE_URL` | `base_url` | required, except for `claude_code` and `codex_cli` |
| `OPTLIB_MODEL` | `model` | the configuration's `model` or `--model` |
| `OPTLIB_API_KEY` | `api_key` | required, except for `claude_code` and `codex_cli` |
| `OPTLIB_SEARCH_ENDPOINT` | `search_endpoint` | no web search through the provider |
| `OPTLIB_SEARCH_QUERY_LIMIT` | `search_query_limit` | 128 |
| `OPTLIB_THINKING` | `options.thinking` (`disabled`) | no thinking switch |
| `OPTLIB_MAX_OUTPUT_TOKENS` | `max_output_tokens` | 12000 |
| `OPTLIB_JSON_MODE` | `json_mode` (`true` or `false`) | `true`, except for `anthropic_messages` |

[`.env.example`](.env.example) lists them. A copy named `.env`, which Git ignores, is loaded into the shell with `set -a; . ./.env; set +a` before `python run.py serve` or a workflow command. The variables pass the same validation as a provider file, and an invalid value stops the command, or makes the service report its default provider as invalid, with a message that names the variable and never its value. `python -m instance_factory provider` shows the provider a run would use, without its key and without a model call.

A command takes the provider file `--credentials` names; otherwise the environment's provider when `OPTLIB_BASE_URL`, `OPTLIB_API_KEY` or `OPTLIB_PROTOCOL` is set; otherwise the provider file `OPTLIB_CREDENTIALS` names. `python run.py serve --credentials FILE` sets the service's default provider in the same way. Without any of them there is no default provider, and the workspace asks for one under **API providers**.

A provider file suits several providers, such as a separate review provider (`--review-credentials`) or a benchmark (`--credentials`): a JSON provider file, or a file of quoted `api_key`, `base_url` and `model` assignments for a Chat Completions endpoint. Such a file may also hold `thinking = "disabled"`, the `options.thinking` of an endpoint with a thinking switch, and `search_endpoint`, the provider's web search with the default query limit. The UI/API adds further profiles. The model comes from the provider, else from the configuration's `model` or `--model`; the shipped configuration names none, and a provider without a model is refused. Reusing an accepted generator requires no model provider.

The key of the default provider stays in the service's environment. A run receives it in its private credential snapshot alone, and the workflow process starts without the provider variables. Compute jobs unset every variable whose name ends in `_API_KEY`, and their sandbox hides the provider files.

## Generate a batch

The workflow page (`/workflow`) presents six selectable stages: find sources, formulate the model, write the generator, review and repair, generate and validate, and publish and reuse. Each stage shows a short summary, output filenames, and an abbreviated example file from the workflow's run on air05. **View details** expands the inputs, actions, and notes. Below the stages, the verification loop replays recorded runs over every gate a candidate passes.

1. Open **Create → New problem** in your local workspace. On the public demo, **Create a request** prepares a downloadable request without starting computation.
2. In **Problem**, describe the task and add optional sources. Data requirements and permission to synthesize missing data are under **More problem details**.
3. In **Model & quantity**, choose your API provider and instance count. Seeds, solve budget, and problem-specific JSON parameters are under **Advanced settings**. Provider setup opens in a new tab so your draft remains available; use **Refresh providers** after saving.
4. In **Review**, check the task and outputs, then launch. The run opens in **Results** with live progress.
5. In **Files**, select an instance and download its MPS, data, generator, or bundle. **Checks** shows validation scope; **Run details** contains events and expandable source/model records. Use **Generate more instances** to reuse an accepted generator without model API calls.
6. After acceptance the run publishes the generator; **Files** lists each publish step as it finishes. **Open the page** shows the published entry (`/workspace/entry?run=ID`) as the library shows its entries, and the generator folder `<family>.zip` downloads beside it.

A model first proposes searches and candidate URLs. Runtime code follows the publications a MIPLIB instance page cites, searches OpenAlex, Semantic Scholar, arXiv, Optimization Online and ZIB-Opus for open copies, searches the web through the model provider's own search when the provider names one (`search_endpoint`, under the same key), and fetches public documents and their linked papers. Fetched text becomes document evidence, and the problem is defined from a retrieved source that states it. With no retrieved documents, the workflow uses the user's description and labels inferred formulation details. If synthetic data are disallowed and required data remain unavailable, specification stops with missing requirements.

The run's `collection` setting selects the form of the model. A MILP has explicit linear rows and objective and binary, integer or continuous variables, at least one of them integer; nonlinear source models are linearized in the specification, with the transformation recorded. A QP has linear rows and a quadratic objective, and its collection (convex QP, nonconvex QP, MIQP or QUBO) is the one its validated model measures. An SDP has positive semidefinite matrix variables and linear constraints. Validation solves MILPs with SCIP, QPs with COPT and SDPs with BRISK unless the run names another solver ([EVALUATION.md](EVALUATION.md#solvers)).

Generic acceptance checks mathematical structure, reproducibility, distinct model matrices, the model file's roundtrip, and the incumbent's bounds, integrality, rows and objective (for an SDP, its constraints and the eigenvalues of its matrix variables). It reports `scope: "structural_and_numerical"`, `source_alignment: "agent_reviewed"`, and `domain_validation: "not_available"`. A time-limited solve with a checked incumbent passes and records its gap. A solve without an incumbent fails the attempt and keeps the model's constraints unchanged.

Generators claiming feasibility by construction must include a complete named-variable
`feasibility_witness` in their data. If supplied, it is independently substituted into
every model constraint before solving; the validation record distinguishes a checked
witness from one that was not provided. This also applies to unfamiliar problem types.

Before compute validation in a full generic workflow, three reviews read the candidate: a code review, in the adversarial stance, looks for a solution the code admits and the problem forbids, or the reverse; a fidelity review checks from the task and its sources that the code builds the problem the task names; and a data-recipe review checks that `generate_data` follows the specification's data recipe. A review rejects only a violation it shows in the code. Two independently written models also check the formulation numerically on the same data.

Each data recipe step records its basis: a parameter, a rule the sources state, a fit to the original instance, a user requirement, or an assumption.

Run metadata and private credentials live in the ignored `.factory/` directory. Working runs use scratch storage. When a run passes acceptance, the service automatically archives it under `results/product-runs/<run-id>/` on project storage and serves downloads from that durable copy. The scratch original is retained. Failed archival remains pending and is retried. Stopping the web server does not cancel an active compute job; use the run's cancel control when cancellation is intended. It stops Slurm jobs with `scancel` and local tasks through their recorded process groups.

## Call the API from another agent

The live API uses the same local address as the website. Scripts authenticate with `Authorization: Bearer <local-access-token>`. Write requests additionally need `X-Factory-Token` from the authenticated `/api/health` response. These are workspace credentials, distinct from a model provider's key.

For a read-only request from the repository on the service host:

```bash
optlib_access_token=$(cat .factory/access-token)
curl --fail --silent --show-error \
  -H "Authorization: Bearer $optlib_access_token" \
  http://127.0.0.1:18765/api/runs
unset optlib_access_token
```

After configuring a provider, this Python example starts a custom workflow. It uses the first saved provider and makes model API calls when the workflow runs:

```python
import json
from pathlib import Path
from urllib.request import Request, urlopen

base = "http://127.0.0.1:18765/api/"
headers = {
    "Authorization": "Bearer " + Path(".factory/access-token").read_text().strip(),
    "Content-Type": "application/json",
}

def call(route, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request(base + route, data=data, headers=headers), timeout=30) as response:
        return json.load(response)

headers["X-Factory-Token"] = call("health")["csrf_token"]
providers = call("providers")["providers"]
if not providers:
    raise SystemExit("Configure a provider in the local website first.")
problem = json.loads(Path("configs/custom-problem.example.json").read_text())
created = call("runs", {
    "name": "Production planning batch", "mode": "run", "seeds": [42],
    "provider_id": providers[0]["id"], "problem": problem,
    "solve_time_limit": 30,
})
print(created["run"]["id"])
```

To configure a model provider using the same `call` function:

```python
from getpass import getpass

provider = call("providers", {
    "name": "My model endpoint",
    "protocol": "chat_completions",
    "base_url": "https://your-provider.example/v1",
    "model": "your-model-id",
    "api_key": getpass("Model API key: "),
    "max_output_tokens": 12000,
    "json_mode": True,
    "allow_no_auth": False,
})["provider"]
print(provider["id"])  # The response contains no API key.
```

Use `provider_id: provider["id"]` to select the newly saved provider. Model calls may incur its charges.

The custom `problem` object accepts these fields:

| Field | Meaning and limits |
|---|---|
| `description` | Required nonempty task text, at most 16,000 characters |
| `title` | Optional display title, at most 120 characters |
| `source_urls` | Up to eight public HTTP(S) document or instance URLs |
| `miplib_instance` | Optional instance identifier, at most 100 characters |
| `data_requirements` | Requested scales, distributions, and variations; at most 16,000 characters |
| `allow_synthetic_data` | Boolean, defaults to `true` |
| `parameters` | Arbitrary finite JSON object, at most 16 KB serialized |

Custom requests use `mode: "run"`. Seeds are 1–8 distinct integers from 0 to 2,147,483,647; the interactive API solve limit is 5–120 seconds. Source URLs cannot point at local/private resources. The task title and MIPLIB identifier do not need to match a registered family.

After a run is accepted, reuse it through the same `call` helper:

```python
accepted_id = "REPLACE_WITH_ACCEPTED_RUN_ID"
if call("runs/" + accepted_id)["run"]["state"] != "complete":
    raise SystemExit("The source run has not been accepted.")
reused = call("runs", {
    "name": "New production seeds", "mode": "generate",
    "generator_run_id": accepted_id, "seeds": [101, 102],
    "solve_time_limit": 30,
})
print(reused["run"]["id"])
```

Reuse verifies the accepted generator hash and provenance, preserves its problem, and makes no model API calls. Omit `provider_id` and `problem`. To change a parameter, add `"parameters": {"items": 12}`; only parameters declared in the accepted run's `parameter_schema.json` can change, and only within their validated ranges.

The CLI supports the same task via `--problem-file configs/custom-problem.example.json`, or `--description`, repeated `--source-url`, `--miplib-instance`, and `--data-requirements`. For CLI reuse, copy the accepted run's `config.json`, change its seeds/solve budget, and pass that configuration with `generate --generator <accepted-run>/generator.py`. See [README.md](README.md#build-a-generator-for-a-new-problem) for complete commands.

To revisit an unfamiliar family after external review, put the findings in a text file and resume before review in a fresh run directory:

```bash
python run.py run \
  --config runs/source-run/config.json \
  --resume-from runs/source-run \
  --review-feedback-file runs/semantic-feedback.txt \
  --run-dir runs/reviewed-run
```

For example, feedback can ask reviewers to verify that end-of-horizon backlog is zero when all demand must be served by the horizon, and to identify the enforcing constraint or a counterexample. `--review-feedback-file` applies to `run`, with or without `--resume-from`; it is not an API request field. Resume selects the latest available implementation and records its source in `resumed_from.json`. The workflow records `review_feedback.json`, sends the findings to the primary review, separate adversarial review and repair, and reruns validation. A successful replacement has a new acceptance record; the prior numerical result is not silently relabeled as a corrected model.

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | Live capabilities and write token |
| `GET /api/providers` | Saved profiles with secrets omitted |
| `POST /api/providers` | Create a private provider profile |
| `GET /api/catalog` | Custom-workflow capabilities, reference examples, defaults, and limits |
| `GET /api/runs` / `POST /api/runs` | List runs / submit a batch |
| `GET /api/runs/<id>` | State (`publishing` while the publish stage runs), events, instances, validation, and `published`: each publish step and the published page record |
| `GET /api/runs/<id>/instances/<seed>` | Data, solution, and manifest |
| `GET /api/runs/<id>/artifacts/model.mps.gz?seed=<seed>` | Download an instance model |
| `GET /api/runs/<id>/artifacts/bundle.zip` | Download the allowed artifact bundle |
| `GET /api/runs/<id>/artifacts/entry.json`, `patterns.json`, `library.zip` | The published page record, its nonzero patterns, and the generator folder `<family>.zip` |
| `POST /api/runs/<id>/cancel` | Cancel a managed active run |
| `GET /api/library` | The collections of the local library (`library/collections.json`) and their accepted generators, with schemas, validation summaries and difficulty curves |
| `GET /api/openapi.json` | OpenAPI schema |

Custom run responses use `family: "custom_milp"` and `visualization.kind: "generic"`. Dimensions remain `null` before accepted manifests exist, then report observed dimensions from the first accepted instance; each instance also has its own dimensions. Run detail includes `config.problem`, `source_registry`, `discovery`, available `artifacts`, and the worker's validation scope. `can_reuse_generator` indicates an accepted source is available.

`summary.synthetic_data_permitted` records whether the task allows synthesis; the specification's classified assumptions and the accepted data recipe say which values are synthesized.

The API serves defined artifacts, not arbitrary repository files or raw API traces. Custom bundles include available `problem.json`, `discovery.json`, `review.json`, `review_feedback.json`, source citations/hashes, specification, recipe, generated data, solution, MPS, and validation metadata. The accepted review is copied to the run root for inspection and export. Data/solution downloads preserve their bytes and arbitrary field names. Credentials and raw paper snapshots are excluded. The standalone website bundles a public OpenAPI document for inspection without a live backend.

## Build and maintain the frontend

The frontend lives in `web/` and builds to `web/dist/local/`. On a Slurm cluster, submit the build to a compute node (the job takes its account and partition from `SBATCH_ACCOUNT` and `SBATCH_PARTITION`):

```bash
mkdir -p logs
sbatch --test-only scripts/build_web.sbatch
sbatch --parsable scripts/build_web.sbatch
```

The script installs dependencies when their inputs change, checks TypeScript, and builds the frontend. Save the job ID; inspect `squeue -j JOB_ID`, then `sacct -j JOB_ID`, `seff JOB_ID`, and its logs. Use a completed job with exit code `0:0` and successful build output before opening the new frontend.

The website reads the library and the public API schema:

```bash
python scripts/export_library.py
python scripts/export_api_schema.py
```

These commands copy each entry's page record and downloads and export the current public API schema; they perform no generation or solving. Credentials, downloaded papers, and full experiment traces are excluded. Re-export after changing the library or the API contract, then rebuild. Updating source files alone does not update an already deployed website.

For frontend and Python verification on a Slurm cluster:

```bash
sbatch --parsable scripts/check_product.sbatch
```

See [DEPLOYMENT.md](DEPLOYMENT.md) for GitHub Pages and self-hosting, and [AGENT_FLOW.md](AGENT_FLOW.md) for executable stages and events.

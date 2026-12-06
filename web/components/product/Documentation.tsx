import {ArrowRight} from 'lucide-react';
import {CodeBlock} from './SiteChrome';
import {sitePath} from '../../lib/site-path';
import {useActiveSection} from '../library/Contents';

const apiExample=`import json
from pathlib import Path
from urllib.request import Request, urlopen

base = "http://127.0.0.1:8765/api/"
headers = {
    "Authorization": "Bearer " + Path(".factory/access-token").read_text().strip(),
    "Content-Type": "application/json",
}

def call(route, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request(base + route, data=body, headers=headers)) as response:
        return json.load(response)

headers["X-Factory-Token"] = call("health")["csrf_token"]
providers = call("providers")["providers"]
if not providers:
    raise SystemExit("Configure an API provider in the local app first.")
created = call("runs", {
    "name": "My custom instance batch",
    "mode": "run",
    "provider_id": providers[0]["id"],
    "seeds": [20261110],
    "problem": {
        "title": "Production planning",
        "description": "Generate a MILP with production, inventory, capacity and setup decisions.",
        "source_urls": [],
        "data_requirements": "Use synthetic demand with recorded assumptions.",
        "allow_synthetic_data": True,
        "parameters": {"plants": 5, "periods": 12}
    },
    "solve_time_limit": 30
})
print(created["run"]["id"])`;
/** The sidebar of /docs: the sections for people who build generators with the workflow. */
const topics=[{id:'overview',label:'Overview'},{id:'quick-start',label:'Quick Start'},{id:'installation',label:'Installation'},{id:'providers',label:'Model API'},{id:'workflow',label:'Running the workflow'},{id:'outputs',label:'Run outputs'}];

export default function Documentation(){
  const active=useActiveSection(topics.map(topic=>topic.id));
  const link=(id:string,label:string)=><a href={sitePath(`/docs#${id}`)} aria-current={id===active?'true':undefined}>{label}</a>;
  return <div className="site-container lib-page lib-with-toc lib-docs"><nav className="lib-toc" aria-label="Documentation topics"><ul>
    {topics.map(topic=><li key={topic.id}>{link(topic.id,topic.label)}</li>)}
  </ul></nav><div className="lib-main"><header className="lib-intro"><h1>Documentation</h1><p>The documentation explains how to install the workflow and build an instance generator for your own problem.</p></header><>
<DocSection id="overview" title="Overview">
  <p>The workflow that wrote the library's generators can write one for your problem. It starts from a description, a paper or a MIPLIB instance name and finds the sources that define the problem. It then writes a generator and accepts it only after the reviews pass and compute jobs have solved and checked its instances. The accepted generator becomes a library entry with a page and a folder that <code>generate.py</code> runs.</p>
  <p>The workflow runs in your own Python service, with your model API and your compute backend. Runs from the workspace build MILP generators. Their models have at least one integer or binary variable. A nonlinear source model is linearized, and the run records the linearization. To build a generator for another collection, run the workflow from the command line with <code>collection</code> in the run configuration set to <code>convex-qp</code>, <code>nonconvex-qp</code>, <code>miqp</code>, <code>qubo</code> or <code>sdp</code>.</p>
  <p>The <a href={sitePath('/workflow#workflow')}>workflow page</a> shows its six stages with real output.</p>
</DocSection>
<DocSection id="quick-start" title="Quick Start">
  <p>These steps run the workflow from the command line on your own machine and end with a generator for your problem. A coding agent can also do them for you, with the instruction on the <a href={sitePath('/workflow')}>Customize</a> page.</p>
  <h3>1. Install the workflow</h3>
  <p>The workflow requires Python 3.11 or later. The last command submits a small compute job that tests the environment; on a cluster, set the backend first as <a href={sitePath('/docs#installation')}>Installation</a> describes.</p>
  <CodeBlock label="TERMINAL" code={'git clone https://github.com/optlib-org/optlib.git && cd optlib\npython3 -m venv .venv && source .venv/bin/activate\npip install -r requirements.lock && pip install -e . --no-deps\npython -m instance_factory compute check'}/>
  <h3>2. Connect your AI API</h3>
  <p>The workflow reads the model provider from environment variables. With a Claude Code or Codex login, the protocol <code>claude_code</code> or <code>codex_cli</code> and the model suffice, and no key is needed. Any other API also takes its base URL and key, as <a href={sitePath('/docs#providers')}>Model API</a> describes.</p>
  <CodeBlock label="TERMINAL" code={'export OPTLIB_PROTOCOL=claude_code\nexport OPTLIB_MODEL=MODEL_ID'}/>
  <h3>3. Describe your problem</h3>
  <p>The task file gives the problem in your own words and at least one paper or page that states it.</p>
  <CodeBlock label="task.json" code={'{\n  "description": "Schedule exams into time slots so that no student has two exams at once, and spread each student\'s exams apart.",\n  "source_urls": ["https://doi.org/..."]\n}'}/>
  <h3>4. Follow the run</h3>
  <p>A run takes from tens of minutes to a few hours. The status command shows the stage it has reached and, at the end, whether the generator was accepted.</p>
  <CodeBlock label="TERMINAL" code={'python -u -m instance_factory run --config configs/default.json --problem-file task.json \\\n  --run-dir runs/first-run > first-run.log 2>&1 &\npython -m instance_factory status --run-dir runs/first-run'}/>
  <h3>5. Generate instances</h3>
  <p>An accepted run publishes its generator in the same form as a library download. Unpack it and generate instances of any size.</p>
  <CodeBlock label="TERMINAL" code={'unzip runs/first-run/publish/site/*.zip -d my-problem && cd my-problem\npython generate.py --describe\npython generate.py --scale 4 --seeds 1-10'}/>
</DocSection>
<DocSection id="installation" title="Installation">
  <p>The service requires Python 3.11 or later, and its frontend builds with Node 22. Run the following from the repository root:</p>
  <CodeBlock label="PYTHON ENVIRONMENT" code={'python3 -m venv .venv\nsource .venv/bin/activate\npip install -r requirements.lock\npip install -e . --no-deps'}/>
  <CodeBlock label="FRONTEND BUILD" code={'cd web\nnpm ci\nnpm run build'}/>
  <p>Start the service from the repository root, in that environment. Its default model provider comes from the environment variables described under <a href={sitePath('/docs#providers')}>Model API</a>, which the first line loads from <code>.env</code>. The service listens on loopback only and prints a link with an access token.</p>
  <CodeBlock code={'set -a; . ./.env; set +a\npython run.py serve --port 8765'}/>
  <p>If the service runs on another machine, forward the port from your computer to that host (<code>hostname -f</code> there prints its name) and open the printed link.</p>
  <CodeBlock label="YOUR COMPUTER / SSH" code="ssh -N -L 8765:127.0.0.1:8765 YOUR_USER@SERVICE_HOST"/>
  <p>Generation and solving run as compute jobs, either on the service machine's own CPUs under a CPU cap or through a batch job scheduler. Save the settings in <code>configs/compute.local.json</code>, starting from <code>configs/compute.example.json</code>. The settings name the backend, the CPU cap, the Python environment that the jobs activate and, for a job scheduler, its account and queue.</p>
  <CodeBlock label="configs/compute.local.json" code={'{"backend": "local", "max_cpus": 16, "environment": "/path/to/venv"}'}/>
  <p>Then run <code>python -m instance_factory compute check</code>. It submits a small job that checks the environment, the self-test and the sandbox.</p>
</DocSection>
<DocSection id="providers" title="Model API">
  <p>In the local app, open API providers and enter the protocol, the API base URL, the model ID and the key. The protocol is chosen explicitly and does not depend on the model name.</p>
  <div className="lib-table-wrap"><table className="lib-table"><thead><tr><th>Protocol</th><th>What the service sends</th><th>Example API root</th></tr></thead><tbody><tr><td><code>chat_completions</code></td><td>POST to <code>/chat/completions</code> with bearer authentication</td><td><code>https://your-provider.example/v1</code></td></tr><tr><td><code>anthropic_messages</code></td><td>POST to <code>/messages</code> with Anthropic's key and version headers</td><td><code>https://api.anthropic.com/v1</code></td></tr><tr><td><code>openai_responses</code></td><td>POST to <code>/responses</code> with bearer authentication</td><td><code>https://api.openai.com/v1</code></td></tr><tr><td><code>claude_code</code></td><td>Runs <code>claude -p</code> under its login: a Claude subscription instead of an API key</td><td>none</td></tr><tr><td><code>codex_cli</code></td><td>Runs <code>codex exec</code> under its login: a ChatGPT subscription instead of an API key</td><td>none</td></tr></tbody></table></div>
  <p>Give the API root, and the service appends the operation path. External APIs must use HTTPS. An endpoint on the service machine can use HTTP, and a Chat Completions endpoint there can run without a key. Keys stay on the service machine, in its environment or in private files. The API never returns them, and configuration exports leave them out. A provider is first called when a run starts.</p>
  <ul className="lib-steps lib-bullets">
    <li><strong>JSON mode</strong> is on by default. Turn it off for an endpoint that does not support it. Anthropic Messages asks for JSON in the prompt instead.</li>
    <li><strong>Output tokens</strong> range from 256 to 32,768 per call. Choose a limit your model supports. On OpenAI's own API, Chat Completions requests send it as <code>max_completion_tokens</code>.</li>
    <li><strong>Disable thinking mode</strong> (Chat Completions only) sends a setting that turns thinking off. Select it only for an endpoint that supports it.</li>
    <li><strong>Reasoning effort</strong> sets the effort of implementation and repair calls, as adaptive thinking on Anthropic Messages and as reasoning effort on OpenAI models. Each model accepts its own levels.</li>
    <li><strong>Claude Code and Codex CLI</strong> run on the service machine, so log in to the client there. At the subscription's usage limit, the run waits for the limit to reset.</li>
  </ul>
  <h3>Environment variables</h3>
  <p>The command line and the service's default provider read the provider from environment variables. Each variable holds the provider setting of the same name.</p>
  <div className="lib-table-wrap"><table className="lib-table"><thead><tr><th>Variable</th><th>Setting</th><th>When unset</th></tr></thead><tbody>{[
    ['OPTLIB_PROTOCOL','The protocol','chat_completions'],
    ['OPTLIB_BASE_URL','The API root','Required for an API'],
    ['OPTLIB_MODEL','The model ID','The model of the run configuration'],
    ['OPTLIB_API_KEY','The key','Required for an API'],
    ['OPTLIB_SEARCH_ENDPOINT','The web search of the provider','No search through the provider'],
    ['OPTLIB_SEARCH_QUERY_LIMIT','The characters of a search query','128'],
    ['OPTLIB_THINKING','disabled, for an endpoint with a thinking switch','No thinking switch'],
    ['OPTLIB_MAX_OUTPUT_TOKENS','The output tokens per call','12000'],
    ['OPTLIB_JSON_MODE','true or false','true, except for Anthropic Messages'],
  ].map(([variable,setting,unset])=><tr key={variable}><td><code>{variable}</code></td><td>{setting}</td><td>{unset}</td></tr>)}</tbody></table></div>
  <p>The file <code>.env.example</code> in the repository lists these variables. A copy named <code>.env</code>, which Git ignores, holds the values and is loaded into the shell before the workflow or the service starts. The protocols <code>claude_code</code> and <code>codex_cli</code> take no base URL or key.</p>
  <CodeBlock label=".env" code={'OPTLIB_PROTOCOL=chat_completions\nOPTLIB_BASE_URL=https://your-provider.example/v1\nOPTLIB_MODEL=model-a\nOPTLIB_API_KEY=your-api-key'}/>
  <CodeBlock label="TERMINAL" code={'set -a; . ./.env; set +a\npython -m instance_factory provider'}/>
  <p>The second command shows the provider a run would use, without its key and without a model call. A missing or invalid variable stops it with a message that names the variable.</p>
  <h3>Provider file</h3>
  <p>A provider file holds the same settings as a JSON object. The option <code>--credentials</code> names one for a run and takes precedence over the variables, which suits work with several providers. Without the variables, the command line and the service read the provider file that <code>OPTLIB_CREDENTIALS</code> names. The file stays outside the repository.</p>
  <CodeBlock label="PROVIDER FILE" code={'{\n  "protocol": "chat_completions",\n  "base_url": "https://YOUR_HOST/v1",\n  "model": "YOUR_MODEL_ID",\n  "api_key": "YOUR_PROVIDER_KEY",\n  "max_output_tokens": 8192,\n  "json_mode": true\n}'}/>
  <p>A provider whose API includes a web search can name it as <code>search_endpoint</code>, an address on the host of the API root, with <code>search_query_limit</code> for the length of a query (128 characters by default). Source discovery then also searches the web there under the same key. Without it, discovery uses the public literature indexes alone.</p>
  <p className="lib-more-link"><a href={sitePath('/providers')}>Configure a provider<ArrowRight size={15} aria-hidden="true"/></a></p>
</DocSection>
<DocSection id="workflow" title="Running the workflow">
  <p>In the workspace, choose <strong>Create → New problem</strong>. Describe the problem and add any source links. Data requirements are under More problem details. Then choose the provider and the number of instances. The seeds, the solve limit and problem parameters are under Advanced settings. Review the request, launch it and follow the run in <strong>Results</strong>. The <a href={sitePath('/workflow#workflow')}>workflow page</a> shows what each stage does.</p>
  <p>A workspace run makes 1 to 8 instances, with a solve limit of 5 to 120 seconds per instance. The service runs at most two workflows at once.</p>
  <p>When a review or a check rejects the generator for a fixable reason, the author receives the failure as feedback and writes a corrected version. The corrected version is reviewed and validated again. A run makes at most four repairs, a number set by <code>max_repairs</code> in <code>configs/default.json</code>.</p>
  <p>A run fails when its repairs run out or when a failure cannot be repaired. Such failures include a problem without an available source, a missing essential detail and a failed API call or compute job. The last event in Run details gives the reason, and the run's folder keeps every rejected attempt with its feedback.</p>
  <p><strong>Reuse without API calls.</strong> On an accepted run, choose Generate more instances to make instances for new seeds. The run reuses the generator and makes no model API calls.</p>
  <p>To run the workflow from the command line:</p>
  <CodeBlock label="COMMAND LINE" code={'python -m instance_factory run \\\n  --config configs/default.json \\\n  --problem-file configs/custom-problem.example.json \\\n  --run-dir runs/my-first-run'}/>
  <p>The problem file holds the task with its description, source links, data requirements and parameters. The run takes its model provider from the environment variables described under <a href={sitePath('/docs#providers')}>Model API</a>, or from the provider file that <code>--credentials</code> names. Each run needs a new <code>--run-dir</code>. For another collection, copy <code>configs/default.json</code>, add <code>"collection": "convex-qp"</code> or another collection's ID, and pass the copy as <code>--config</code>.</p>
</DocSection>
<DocSection id="outputs" title="Run outputs">
  <p>Download a run's files from the Files tab of its results in the local app.</p>
  <div className="lib-table-wrap"><table className="lib-table"><thead><tr><th>File</th><th>Contents</th></tr></thead><tbody>{[['model.mps.gz','The model of an instance, as compressed MPS.'],['data.json','The instance data drawn for the seed.'],['solution.json','The best solution found, with its objective and solve status.'],['manifest.json','The instance\'s parameters, sizes, hashes and check results.'],['generator.py','The accepted generator.'],['problem.json','The task as you gave it.'],['source_registry.json','The sources: links and extracted text.'],['specification.json','The model and the data recipe, written before the code.'],['summary.json','The run\'s acceptance and validation record.'],['bundle.zip','One instance\'s files with the generator, sources and checks.'],['entry.json','The published page: formulation, data rules, defaults, scale and source.'],['<family>.zip','The generator folder that generate.py runs.']].map(([name,description])=><tr key={name}><td><code>{name}</code></td><td>{description}</td></tr>)}</tbody></table></div>
  <p>The service keeps runs in its scratch directory and copies each accepted run to <code>results/product-runs/</code> in the repository. In a run's folder, each instance's files are in <code>attempt_N/instances/seed_S/</code>. The accepted generator and the run records are at the top level, and <code>publish/</code> holds the library entry and its page.</p>
</DocSection>
</></div></div>;
}

function DocSection({id,title,children}:{id:string;title:string;children:React.ReactNode}){return <section className="lib-block lib-doc" id={id} aria-labelledby={`${id}-title`}><h2 id={`${id}-title`}>{title}</h2>{children}</section>}

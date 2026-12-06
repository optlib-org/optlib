// Parse LaTeX strings the way the site renders them: reads a JSON list of strings on stdin and writes a JSON list
// holding, for each string, null or KaTeX's parse error. Used by `library typeset` (instance_factory/formulation.py).
import katex from 'katex';

let input = '';
for await (const chunk of process.stdin) input += chunk;
const errors = JSON.parse(input).map(tex => {
  try {
    katex.renderToString(String(tex), {displayMode: true, throwOnError: true, strict: 'ignore'});
    return null;
  } catch (error) {
    return error instanceof Error ? error.message : String(error);
  }
});
process.stdout.write(JSON.stringify(errors));

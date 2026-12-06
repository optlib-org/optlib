import {copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync} from 'node:fs';
import {resolve, join} from 'node:path';

const output = resolve(process.argv[2] || 'dist/local');
// Give Pages real files for every entry route, including direct links and refreshes.
// Library collections and entries are routes too: /library/<collection>/ and /library/<collection>/<family>/.
const index = join(output, 'library', 'index.json');
const library = existsSync(index) ? JSON.parse(readFileSync(index, 'utf8')) : {collections: [], entries: []};
for (const route of ['library', 'workflow', 'docs', 'workspace', 'providers', 'developers', 'usage', 'usage/mps', 'usage/qps', 'usage/dat-s',
  ...library.collections.map(collection => `library/${collection.id}`),
  ...library.entries.map(entry => `library/${entry.collection}/${entry.family}`)]) {
  const directory = join(output, route);
  mkdirSync(directory, {recursive: true});
  copyFileSync(join(output, 'index.html'), join(directory, 'index.html'));
}
copyFileSync(join(output, 'index.html'), join(output, '404.html'));
writeFileSync(join(output, '.nojekyll'), '');

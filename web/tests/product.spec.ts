import {expect, test, type BrowserContext, type Page} from '@playwright/test';
import {mkdir, readFile} from 'node:fs/promises';
import {join} from 'node:path';
import {DEVELOPERS} from '../lib/developers';

const baseURL = process.env.OPTLIB_QA_BASE_URL || 'http://127.0.0.1:8766';
const showcaseURL = process.env.OPTLIB_QA_SHOWCASE_URL;
const pagesURL = process.env.OPTLIB_QA_PAGES_URL;
const screenshotDirectory = process.env.OPTLIB_QA_SCREENSHOT_DIR || '../cache/product-qa';

/** Authenticate outside Playwright's logged request helpers so the access URL
 * never appears in reports, traces, screenshot metadata, or assertion output. */
async function authenticate(context: BrowserContext) {
  const token = process.env.OPTLIB_QA_TOKEN;
  if (!token) throw new Error('The browser QA runner must provide OPTLIB_QA_TOKEN.');
  let cookie: string | null = null;
  let status = 0;
  try {
    const response = await fetch(`${baseURL}/?access_token=${encodeURIComponent(token)}`, {
      redirect: 'manual', signal: AbortSignal.timeout(10_000),
    });
    status = response.status;
    cookie = response.headers.get('set-cookie');
    await response.arrayBuffer();
  } catch {
    throw new Error('The private local bootstrap request could not reach the QA server.');
  }
  if (status !== 303 || !cookie?.startsWith('factory_session=')) {
    throw new Error('The QA server did not return its expected authenticated session redirect.');
  }
  const value = cookie.split(';', 1)[0].slice('factory_session='.length);
  await context.addCookies([{name: 'factory_session', value, url: baseURL,
    httpOnly: true, sameSite: 'Strict'}]);
}

async function openLive(page: Page) {
  await authenticate(page.context());
  await page.goto('/workspace');
  await expect(page.getByTestId('workspace-mode')).toContainText(/connected/i);
  await expect(page.getByRole('heading', {level: 1, name: 'Start a workflow'})).toBeVisible();
  await expect(page.getByRole('button', {name: 'New problem', exact: true})).toBeVisible();
}

async function openBuilder(page: Page) {
  await page.getByRole('button', {name: 'New problem', exact: true}).click();
  const dialog = page.getByRole('dialog', {name: 'Generate instances', exact: true});
  await expect(dialog).toBeVisible();
  return dialog;
}

/** Follows a link of the header's Customize menu, opening the menu first. */
async function customLink(page: import('@playwright/test').Page, name: string) {
  const navigation = page.getByRole('navigation', {name: 'Product navigation', exact: true});
  const menu = navigation.getByRole('button', {name: 'Customize', exact: true});
  await menu.click();
  await expect(menu).toHaveAttribute('aria-expanded', 'true');
  await navigation.getByRole('link', {name, exact: true}).click();
}

async function artifact(download: import('@playwright/test').Download) {
  const path = await download.path();
  if (!path) throw new Error('The browser did not retain its downloaded artifact.');
  return readFile(path);
}

/** A collection of the library as index.json lists it. */
type Collection = {id: string; acronym: string; title: string; form: string; count: number;
  files: {name: string; format: string; anchor: string; description: string}[]};

/** The release as the site shows it, from the repository's version.json. */
async function release() {
  const {version, stage} = JSON.parse(await readFile(new URL('../../version.json', import.meta.url), 'utf8'));
  return `v${version} ${stage}`;
}

test('the preview notice stands above every page and asks for feedback by email', async ({page}) => {
  await page.goto('/');
  const notice = page.getByRole('complementary', {name: 'Notice', exact: true});
  await expect(notice).toBeVisible();
  await expect(notice).toContainText('Preview version. OPTLIB is under active development.');
  await expect(notice.getByRole('link', {name: 'zikai.xiong@northwestern.edu', exact: true})).toHaveAttribute('href', 'mailto:zikai.xiong@northwestern.edu');
  await expect(notice.getByRole('button')).toHaveCount(0);
  await page.goto('/usage');
  await expect(page.getByRole('complementary', {name: 'Notice', exact: true})).toBeVisible();
});

test('the homepage leads with the library and reaches the workflow, Quick Start and documentation', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  const collections = library.collections as Collection[];
  await page.goto('/');
  await expect(page.getByRole('heading', {level: 1, name: 'OPTLIB', exact: true})).toBeVisible();
  // The release stands beside the title and in the footer, read from version.json.
  await expect(page.locator('.lib-title .lib-release')).toHaveText(await release());
  await expect(page.getByRole('contentinfo')).toContainText(await release());
  await expect(page.getByRole('contentinfo')).toContainText('Realistic, validated, scalable instance generators for optimization problems.');
  await expect(page.getByRole('contentinfo')).toContainText('Hongpei Li and Zikai Xiong, Northwestern University');
  // How to cite: a BibTeX entry with the release's version.
  const {version, stage} = JSON.parse(await readFile(new URL('../../version.json', import.meta.url), 'utf8'));
  await expect(page.getByRole('heading', {level: 2, name: 'How to cite', exact: true})).toBeAttached();
  await expect(page.locator('section#cite pre')).toContainText(`version = {${version}-${stage}}`);
  // A table of the collections by name and abbreviation, what each level means, and the classes.
  const facts = page.locator('table.lib-facts');
  await expect(facts.locator('thead tr').first().locator('th')).toHaveText(['Collection', 'Problems', 'Classes', 'Levels', 'File format']);
  await expect(facts.locator('tbody tr')).toHaveCount(collections.length);
  for (const collection of collections) {
    // Each collection, with or without problems: its name and abbreviation alone, how many it holds, and its files.
    const row = facts.locator('tbody tr', {has: page.getByRole('link', {name: `${collection.title} (${collection.acronym})`, exact: true})});
    await expect(row.locator('th')).toHaveText(`${collection.title} (${collection.acronym})`);
    await expect(row.locator('td').first()).toHaveText(String(collection.count));
    await expect(row.locator('td').last()).toHaveText(collection.files.map(file => file.name).join(', '));
    if (!collection.count) await expect(row.locator('td').nth(1)).toHaveText('0');
  }
  // The levels have a column each under one heading.
  await expect(facts.locator('thead tr').nth(1).locator('th')).toHaveText(['Scenario', 'Synthetic', 'Imitation']);
  const rated = library.entries.filter((entry: {level?: {name: string} | null}) => entry.level);
  if (rated.length) {
    // Each level's count leads to the entry's collection filtered by that level.
    const name = rated[0].level.name;
    const row = facts.locator('tbody tr', {has: page.getByRole('link', {name: new RegExp(`\\(${collections.find(item => item.id === rated[0].collection)!.acronym}\\)$`)})});
    await expect(row.getByRole('link', {name: new RegExp(`^\\d+ ${name}$`)}))
      .toHaveAttribute('href', new RegExp(`/library/${rated[0].collection}\\?level=${name.toLowerCase()}$`));
  }
  // The levels, each with how its instances are made and an example; no counts.
  await expect(page.getByRole('heading', {level: 2, name: 'Constraint matrices', exact: true})).toHaveCount(0);
  const levels = page.locator('table.lib-levels');
  await expect(levels.locator('tbody th')).toHaveText(['Scenario', 'Synthetic', 'Imitation']);
  await expect(levels.locator('thead th')).toHaveCount(3);
  await expect(page.getByRole('heading', {level: 2, name: 'Problems by class', exact: true})).toBeVisible();
  await expect(page.getByRole('main').getByRole('link', {name: `All ${library.entries.length} problems`, exact: true})).toBeVisible();
  // Add instances copies the instruction for a coding agent and shows it in a card, as an agent-first site does.
  await expect(page.getByRole('navigation', {name: 'Product navigation', exact: true}).getByRole('link', {name: 'Home', exact: true})).toHaveAttribute('aria-current', 'page');
  await page.context().grantPermissions(['clipboard-read', 'clipboard-write']);
  const add = page.getByRole('button', {name: 'Add instances', exact: true});
  await add.click();
  const card = page.getByRole('dialog', {name: 'Add instances', exact: true});
  await expect(card).toBeVisible();
  await expect(card.getByRole('status')).toHaveText('Copied to your clipboard');
  await expect(card.locator('pre')).toHaveText(/^Read https:\/\/optlib\.org\/contribute\.txt and follow its steps/);
  expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(await card.locator('pre').textContent());
  await page.keyboard.press('Escape');
  await expect(card).toBeHidden();
  await expect(add).toBeFocused();
  // Each problem's page shows how to generate its instances; the homepage does not repeat the commands. It ends with
  // the AI workflow, which generates instances of problems outside the library.
  await expect(page.getByRole('heading', {name: 'Generate instances', exact: true})).toHaveCount(0);
  await expect(page.getByRole('heading', {level: 2, name: 'Generate instances with the AI workflow', exact: true})).toBeVisible();
  // The only code on the homepage is the citation's BibTeX entry.
  await expect(page.getByRole('main').locator('pre')).toHaveCount(1);
  await expect(page.locator('section#cite pre')).toHaveCount(1);
  await expect(page.locator('input[type="password"]')).toHaveCount(0);
  await mkdir(screenshotDirectory, {recursive: true});
  await page.screenshot({path: join(screenshotDirectory, 'library-home.png'), animations: 'disabled', fullPage: true});
  await page.getByRole('main').getByRole('link', {name: 'Customize', exact: true}).click();
  await expect(page).toHaveURL(/\/workflow\/?$/);
  await expect(page.getByRole('heading', {level: 1, name: 'Customize', exact: true})).toBeVisible();
  await expect(page.getByRole('main').getByRole('link', {name: 'Quick Start', exact: true}).first()).toBeInViewport();
  await expect(page.locator('.lp-hero-copy pre')).toContainText('Read https://optlib.org/contribute.txt and follow its steps');
  await expect(page.getByRole('tablist', {name: 'Workflow stages', exact: true})).toBeVisible();
  // The featured library entry: its generator's lines and the nonzero pattern of its model at the defaults.
  const featured=page.getByRole('figure',{name:/^Library entry /});
  await expect(featured).toBeInViewport();
  await expect(featured).toContainText('def build_model');
  await expect(featured.getByRole('img',{name:/constraint matrix/})).toBeVisible();
  await expect(featured.getByRole('link',{name:/air05/})).toHaveAttribute('href',/\/library\/milp\/air05$/);
  await expect(page.getByTestId('workspace-mode')).toHaveCount(0);
  await expect(page.locator('input[type="password"]')).toHaveCount(0);
  await page.screenshot({path: join(screenshotDirectory, 'workflow.png'), animations: 'disabled', fullPage: true});

  await page.getByRole('main').getByRole('link', {name: 'Quick Start', exact: true}).first().click();
  // The Quick Start is a section of the documentation: four steps, each linking to its section.
  await expect(page).toHaveURL(/\/docs\/?#quick-start$/);
  await expect(page.getByRole('heading', {level: 2, name: 'Quick Start', exact: true})).toBeInViewport();
  await expect(page.locator('section#quick-start h3')).toHaveText(['1. Install the workflow', '2. Connect your AI API', '3. Describe your problem', '4. Follow the run', '5. Generate instances']);
  await expect(page.locator('section#quick-start pre').nth(3)).toContainText('python -u -m instance_factory run');
  // The header has four items: the library, its usage, a menu of the pages on building your own benchmarks, and the developers.
  const navigation = page.getByRole('navigation', {name: 'Product navigation', exact: true});
  await expect(navigation.getByRole('link')).toHaveText(['Home', 'Library', 'Usage', 'Developers']);
  await expect(navigation.getByRole('button', {name: 'Customize', exact: true})).toHaveClass(/is-current/);
  await navigation.getByRole('button', {name: 'Customize', exact: true}).click();
  await expect(navigation.getByRole('link')).toHaveText(['Home', 'Library', 'Usage', 'Overview', 'Documentation', 'Developers']);
  await page.keyboard.press('Escape');
  await expect(navigation.getByRole('button', {name: 'Customize', exact: true})).toHaveAttribute('aria-expanded', 'false');
  await expect(navigation.getByRole('button', {name: 'Customize', exact: true})).toBeFocused();
  await customLink(page, 'Documentation');
  await expect(page).toHaveURL(/\/docs\/?$/);
  // The documentation is for people who build their own generators.
  const topics = page.getByRole('navigation', {name: 'Documentation topics', exact: true});
  await expect(topics.getByRole('link')).toHaveText(['Overview', 'Quick Start', 'Installation', 'Model API', 'Running the workflow', 'Run outputs']);
  await expect(page.getByRole('main').getByRole('heading', {level: 2})).toHaveText(['Overview', 'Quick Start', 'Installation', 'Model API', 'Running the workflow', 'Run outputs']);
  const providerCode = page.locator('section#providers pre');
  await expect(providerCode.first()).toContainText('OPTLIB_BASE_URL=https://your-provider.example/v1');
  await expect(providerCode.last()).toContainText('"protocol": "chat_completions"');
  await expect(page.getByRole('main')).toContainText('results/product-runs/');
  await page.goBack();
  await expect(page).toHaveURL(/\/docs\/?#quick-start$/);
  await page.reload();
  await expect(page.getByRole('heading', {level: 2, name: 'Quick Start', exact: true})).toBeVisible();
});

test('the library catalog filters problems and an entry page gives the generate command', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  await page.goto('/library');
  await expect(page.getByRole('heading', {level: 1, name: 'Problems', exact: true})).toBeVisible();
  const rows = page.locator('table.lib-problems tbody tr');
  await expect(rows).toHaveCount(library.entries.length);
  // Every problem of every collection, each row naming its collection and linking to it.
  const collections = library.collections as Collection[];
  await expect(page.getByRole('main')).toContainText(`${library.entries.length} problems in ${collections.length} collections.`);
  await expect(page.locator('table.lib-problems thead th')).toHaveText([/^Problem/, /^Collection/, /^Class/, /^Level/, /^Source/]);
  const first = collections.find(item => item.id === library.entries[0].collection)!;
  await expect(rows.filter({has: page.getByText(library.entries[0].family, {exact: true})}).locator('td').first()
    .getByRole('link', {name: first.acronym, exact: true})).toHaveAttribute('href', `/library/${first.id}`);
  // Columns sort, ascending first.
  await page.getByRole('button', {name: 'Class', exact: true}).click();
  await expect(page.getByRole('columnheader', {name: /^Class/})).toHaveAttribute('aria-sort', 'ascending');
  await page.getByRole('button', {name: 'Class', exact: true}).click();
  await expect(page.getByRole('columnheader', {name: /^Class/})).toHaveAttribute('aria-sort', 'descending');
  type Entry = {collection: string; family: string; title: string; problem_class: string | null;
    files: {patterns?: string | null}; scale?: {steps: {factor: number}[]; formula?: {max_error: Record<string, number | null | undefined>} | null} | null;
    formulation?: {objective: {expression: string; latex?: string | null}; constraints: object[]; symbols?: object[];
      data_rules?: object[]} | null;
    parameters: {name: string; role: string; type: string; adjustable: boolean; default: number;
      minimum: number | null; maximum: number | null}[];
    data_fields?: object[]; solution_fields?: object[]; checker?: boolean};
  const entries = library.entries as Entry[];
  // Every problem links its source: the MIPLIB instance page, else the paper that states its model.
  type Sourced = {family: string; miplib_instance: string | null; reference?: {citation: string; url: string} | null};
  const sourced = library.entries as Sourced[];
  expect(sourced.every(item => item.miplib_instance || item.reference)).toBe(true);
  const sourceCell = (family: string) => rows.filter({has: page.getByText(family, {exact: true})}).locator('td').last();
  const fromMiplib = sourced.find(item => item.miplib_instance)!;
  await expect(sourceCell(fromMiplib.family).getByRole('link')).toHaveAttribute('href',
    `https://miplib.zib.de/instance_details_${fromMiplib.miplib_instance}.html`);
  const fromPaper = sourced.find(item => item.reference);
  if (fromPaper) {
    const link = sourceCell(fromPaper.family).getByRole('link');
    await expect(link).toHaveText(fromPaper.reference!.citation);
    await expect(link).toHaveAttribute('href', fromPaper.reference!.url);
  }
  const entry = entries.find(item => (item.scale?.steps.length || 0) >= 2 && item.files.patterns && item.formulation?.objective.latex)
    || entries.find(item => (item.scale?.steps.length || 0) >= 2) || entries[0];
  // The level filter keeps the problems of one level; each row shows its level as a tag with the level's meaning.
  type Leveled = {level?: {name: string; meaning: string} | null};
  const leveled = (library.entries as Leveled[]).find(item => item.level)?.level;
  if (leveled) {
    const count = (library.entries as Leveled[]).filter(item => item.level?.name === leveled.name).length;
    await page.getByRole('combobox', {name: /^Level/}).selectOption(leveled.name.toLowerCase());
    await expect(rows).toHaveCount(count);
    await expect(rows.first().locator('.lib-level')).toHaveText(leveled.name);
    await expect(rows.first().locator('.lib-level')).toHaveAttribute('title', leveled.meaning);
    await page.getByRole('combobox', {name: /^Level/}).selectOption('all');
    await expect(rows).toHaveCount(library.entries.length);
  }
  const group = entry.problem_class || 'other';
  await page.getByRole('combobox', {name: /^Class/}).selectOption(group);
  await expect(rows).toHaveCount(entries.filter(item => (item.problem_class || 'other') === group).length);
  await page.getByRole('searchbox', {name: 'Search problems'}).fill('no problem has this name');
  await expect(page.getByText('No problems match these filters.', {exact: true})).toBeVisible();
  await page.getByRole('searchbox', {name: 'Search problems'}).fill(entry.family);
  await expect(rows.first()).toContainText(entry.title);
  await rows.first().getByRole('link', {name: entry.title, exact: true}).click();
  await expect(page).toHaveURL(new RegExp(`/library/${entry.collection}/${entry.family}/?$`));
  await expect(page.getByRole('heading', {level: 1, name: entry.title})).toBeVisible();
  await expect(page.locator('.lib-tags a.lib-source-link')).toHaveCount(1);
  // Description, the folded formulation, the scale, the command, the folded parameters, the data fields and the folded
  // solution format.
  await expect(page.locator('main h2')).toHaveText(['Description', ...(entry.formulation ? ['Formulation'] : []),
    ...((entry.scale?.steps.length || 0) >= 2 ? ['Scale'] : []), 'Generate instances', 'Parameters',
    ...(entry.data_fields?.length ? ['Data fields'] : []), ...(entry.solution_fields?.length || entry.checker ? ['Checking a solution'] : [])]);
  const command = page.getByRole('region', {name: 'Generate instances'}).locator('pre');
  await expect(command).toHaveText('python generate.py --seeds 1-10 --out instances/');
  // The breadcrumb names the entry's collection, and each seed writes that collection's files.
  const home = collections.find(item => item.id === entry.collection)!;
  await expect(page.getByRole('navigation', {name: 'Breadcrumb', exact: true}).getByRole('link')).toHaveText(['Library', home.acronym]);
  const files = home.files.map(file => file.name);
  await expect(page.getByRole('region', {name: 'Generate instances'}))
    .toContainText(`Each seed gives ${files.slice(0, -1).join(', ')} and ${files[files.length - 1]}.`);
  if (entry.formulation) {
    const fold = page.locator('details#formulation');
    await expect(fold).toHaveJSProperty('open', false);
    await fold.locator('summary').click();
    await expect(fold).toHaveJSProperty('open', true);
    if (entry.formulation.objective.latex) {
      // The typeset model renders with KaTeX: the objective, every constraint family and every domain, without errors.
      const model = page.getByRole('group', {name: 'Model'});
      await expect(model.locator('.katex').first()).toBeVisible();
      await expect(model.locator('.lib-model-side code')).toHaveCount(entry.formulation.constraints.length);
      await expect(model.locator('.lib-var').first()).toBeVisible();
      if (entry.formulation.symbols?.length) {
        await expect(page.getByRole('heading', {level: 3, name: 'Sets and parameters', exact: true})).toBeVisible();
      }
      await expect(page.locator('.katex-error')).toHaveCount(0);
    } else {
      await expect(page.locator('.lib-objective')).toContainText(entry.formulation.objective.expression);
    }
    if (entry.formulation.data_rules?.length) await expect(page.locator('table.lib-rules tbody tr')).toHaveCount(entry.formulation.data_rules.length);
  }
  const steps = entry.scale?.steps || [];
  if (steps.length >= 2) {
    // The scale slider moves every size parameter together, up to 1024 times the defaults; the command takes the
    // factor, and the figure shows the nonzero pattern of the measured step at or below it.
    const scale = page.getByRole('slider', {name: /^Scale\b/});
    await scale.focus();
    await scale.press('End');
    await expect(command).toContainText('--scale 1024');
    await expect(page.locator('.lib-scale .lib-note')).toContainText(/size formula|extrapolated/);
    // Each count reads "about" unless the size formula gives that count exactly at every measured step.
    const formulaError = entry.scale?.formula?.max_error;
    if (formulaError) for (const [key, label] of [['variables', 'Variables'], ['constraints', 'Constraints'], ['nonzeros', 'Nonzeros']]) {
      const cell = page.locator('.lib-sizes tr', {has: page.getByRole('rowheader', {name: label, exact: true})}).locator('td');
      if (formulaError[key] === 0) await expect(cell).not.toContainText('about');
      else if (formulaError[key] != null) await expect(cell).toContainText(/^about /);
    }
    if (entry.files.patterns) await expect(page.locator('.lib-scale .lib-pattern svg')).toHaveAttribute('aria-label', /nonzeros/);
    await scale.press('PageDown');
    await expect(command).toContainText('--scale ');
    await expect(command).not.toContainText('--scale 1024');
    await scale.press('Home');
    if (steps[0].factor !== 1) await expect(command).toContainText(`--scale ${steps[0].factor}`);
    await page.reload();
    await expect(command).toHaveText('python generate.py --seeds 1-10 --out instances/');
  }
  const parameters = page.locator('details#parameters');
  await parameters.locator('summary').click();
  await expect(parameters).toHaveJSProperty('open', true);
  const tuned = entry.parameters.find(item => item.adjustable && item.role !== 'size' && ['integer', 'number'].includes(item.type)
    && item.minimum != null && item.maximum != null && item.maximum !== item.default);
  if (tuned) {
    // The slider and its number field both set the parameter; the command names what differs from the defaults.
    const slider = page.getByRole('slider', {name: new RegExp(`^${tuned.name}\\b`)});
    await slider.focus();
    await slider.press('End');
    await expect(command).toContainText(`--set ${tuned.name}=${tuned.maximum}`);
    const field = page.getByRole('spinbutton', {name: `${tuned.name} value`});
    await field.fill(String(tuned.default));
    await field.press('Enter');
    await expect(command).not.toContainText(`--set ${tuned.name}=`);
  }
  await page.screenshot({path: join(screenshotDirectory, 'library-entry.png'), animations: 'disabled', fullPage: true});
  await page.setViewportSize({width: 390, height: 844});
  await page.screenshot({path: join(screenshotDirectory, 'library-entry-phone.png'), animations: 'disabled', fullPage: true});
  await page.setViewportSize({width: 1512, height: 1100});
  await page.getByRole('navigation', {name: 'Breadcrumb', exact: true}).getByRole('link', {name: home.acronym, exact: true}).click();
  await expect(page).toHaveURL(new RegExp(`/library/${home.id}/?$`));
  await expect(page.getByRole('heading', {level: 1, name: home.title, exact: true})).toBeVisible();
  await page.goto('/library/milp/no-such-problem');
  await expect(page.getByRole('heading', {level: 1, name: 'No such problem', exact: true})).toBeVisible();
  await expect(page.getByRole('main').getByRole('link', {name: 'Browse the MILP collection', exact: true})).toHaveAttribute('href', '/library/milp');
});

test('data rules name each field of a shared rule, list the steps of a long rule, and give evidence part by part', async ({page}) => {
  const runtimeErrors: string[] = [];
  page.on('pageerror', error => runtimeErrors.push(error.message));
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  type Rule = {field: string | string[]; rule: string | string[]; basis: string; evidence: unknown};
  type Entry = {collection: string; family: string; formulation?: {data_rules?: Rule[]} | null};
  const entries = library.entries as Entry[];
  const cases: [(rule: Rule) => boolean, (row: import('@playwright/test').Locator, rule: Rule) => Promise<void>][] = [
    [rule => Array.isArray(rule.field), (row, rule) => expect(row.locator('th')).toHaveText((rule.field as string[]).join(', '))],
    [rule => Array.isArray(rule.rule), (row, rule) => expect(row.locator('td').first().locator('ol > li')).toHaveCount(rule.rule.length)],
    [rule => rule.basis !== 'parameter' && !!rule.evidence && typeof rule.evidence === 'object' && !Array.isArray(rule.evidence),
      (row, rule) => expect(row.locator('.lib-rule-evidence li')).toHaveCount(Object.keys(rule.evidence as object).length)],
  ];
  for (const [matches, check] of cases) {
    const entry = entries.find(item => item.formulation?.data_rules?.some(matches));
    if (!entry) continue;
    const at = entry.formulation!.data_rules!.findIndex(matches);
    await page.goto(`/library/${entry.collection}/${entry.family}`);
    await page.locator('details#formulation summary').click();
    await check(page.locator('table.lib-rules tbody tr').nth(at), entry.formulation!.data_rules![at]);
  }
  expect(runtimeErrors).toEqual([]);
});

test('a QP entry draws its objective matrix Q above its constraint matrix A and counts the nonzeros of both', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  type Step = {factor: number; nonzeros?: number | null; quadratic_nonzeros?: number};
  type Entry = {collection: string; family: string; files: {patterns?: string | null}; scale?: {steps: Step[]} | null};
  const entry = (library.entries as Entry[]).find(item => ['convex-qp', 'nonconvex-qp', 'miqp'].includes(item.collection) && item.files.patterns
    && (item.scale?.steps.length || 0) >= 2 && item.scale!.steps.every(step => step.nonzeros));
  test.skip(!entry, 'The QP collection has no entry with drawn patterns');
  // The step the defaults are: the largest factor up to 1 (factors that round to the same values share one step).
  const defaults = entry!.scale!.steps.filter(step => step.factor <= 1).pop()!;
  await page.goto(`/library/${entry!.collection}/${entry!.family}`);
  // One picture over the same columns: Q (variables by variables) above A (constraints by variables), each named.
  const figure = page.locator('.lib-scale .lib-pattern-qp');
  await expect(figure.locator('svg')).toHaveAttribute('aria-label', /objective matrix Q, .* nonzeros on and below the diagonal; constraint matrix A, /);
  await expect(figure.locator('.lib-pattern-label')).toHaveText(['Q', 'A']);
  await expect(figure.locator('figcaption')).toContainText('of the objective matrix Q (above) and the constraint matrix A (below), over the same columns');
  // At the defaults (a measured step) the counts are the built ones: A's nonzeros and Q's on and below the diagonal.
  const cell = (label: string) => page.locator('.lib-sizes tr', {has: page.getByRole('rowheader', {name: label, exact: true})}).locator('td');
  await expect(cell('Nonzeros in A')).toHaveText(defaults.nonzeros!.toLocaleString('en-US'));
  await expect(cell('Nonzeros in Q')).toHaveText(defaults.quadratic_nonzeros!.toLocaleString('en-US'));
  await page.locator('.lib-scale').screenshot({path: join(screenshotDirectory, 'library-entry-qp-scale.png'), animations: 'disabled'});
  await page.setViewportSize({width: 390, height: 844});
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
});

test('a QUBO entry draws its objective matrix Q alone, as it has no constraint rows', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  type Step = {factor: number; constraints?: number | null; quadratic_nonzeros?: number};
  type Entry = {collection: string; family: string; files: {patterns?: string | null}; scale?: {steps: Step[]} | null};
  const entry = (library.entries as Entry[]).find(item => item.collection === 'qubo' && item.files.patterns
    && (item.scale?.steps.length || 0) >= 2);
  test.skip(!entry, 'The QUBO collection has no entry with drawn patterns');
  const defaults = entry!.scale!.steps.filter(step => step.factor <= 1).pop()!;
  await page.goto(`/library/${entry!.collection}/${entry!.family}`);
  const figure = page.locator('.lib-scale .lib-pattern-qp');
  await expect(figure.locator('svg')).toHaveAttribute('aria-label', /objective matrix Q, .* nonzeros on and below the diagonal$/);
  await expect(figure.locator('.lib-pattern-label')).toHaveText(['Q']);
  await expect(figure.locator('figcaption')).toContainText('of the objective matrix Q');
  await expect(figure.locator('figcaption')).not.toContainText('constraint matrix A');
  const cell = (label: string) => page.locator('.lib-sizes tr', {has: page.getByRole('rowheader', {name: label, exact: true})}).locator('td');
  await expect(page.locator('.lib-sizes').getByRole('rowheader', {name: 'Nonzeros in A', exact: true})).toHaveCount(0);
  await expect(cell('Constraints')).toHaveText('0');
  await expect(cell('Nonzeros in Q')).toHaveText(defaults.quadratic_nonzeros!.toLocaleString('en-US'));
});

test('an SDP entry draws its objective matrix C above its constraint matrices together and counts the nonzeros of both', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  type Step = {factor: number; nonzeros?: number | null; objective_nonzeros?: number};
  type Entry = {collection: string; family: string; files: {patterns?: string | null}; scale?: {steps: Step[]} | null};
  const entry = (library.entries as Entry[]).find(item => item.collection === 'sdp' && item.files.patterns
    && (item.scale?.steps.length || 0) >= 2);
  test.skip(!entry, 'The SDP collection has no entry with drawn patterns');
  // The step the defaults are: the largest factor up to 1 (factors that round to the same values share one step).
  const defaults = entry!.scale!.steps.filter(step => step.factor <= 1).pop()!;
  await page.goto(`/library/sdp/${entry!.family}`);
  const figure = page.locator('.lib-scale .lib-pattern-sdp');
  await expect(figure.locator('svg')).toHaveAttribute('aria-label', /objective matrix C, .* nonzeros on and above the diagonal; constraint matrices together, /);
  await expect(figure.locator('.lib-pattern-label')).toHaveText(['C', 'A']);
  await expect(figure.locator('figcaption')).toContainText('of the objective matrix C (above) and the constraint matrices A₁ to Aₘ together (below)');
  const cell = (label: string) => page.locator('.lib-sizes tr', {has: page.getByRole('rowheader', {name: label, exact: true})}).locator('td');
  await expect(cell('Nonzeros in A')).toHaveText(defaults.nonzeros!.toLocaleString('en-US'));
  await expect(cell('Nonzeros in C')).toHaveText(defaults.objective_nonzeros!.toLocaleString('en-US'));
  await page.locator('.lib-scale').screenshot({path: join(screenshotDirectory, 'library-entry-sdp-scale.png'), animations: 'disabled'});
});

test('each collection has a page with the form of its problems, its file format and its number of problems', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  const collections = library.collections as Collection[];
  // The library's collections, each with the number of its problems (an empty one with 0).
  expect(collections.map(item => item.id)).toEqual(['milp', 'convex-qp', 'nonconvex-qp', 'miqp', 'qubo', 'sdp']);
  for (const collection of collections) {
    expect(collection.count).toBe(library.entries.filter((entry: {collection: string}) => entry.collection === collection.id).length);
  }
  // The homepage opens a collection: an empty one while there is one, else the last.
  const first = collections.find(item => item.count === 0) ?? collections[collections.length - 1];
  await page.goto('/');
  await page.locator('table.lib-facts').getByRole('link', {name: `${first.title} (${first.acronym})`, exact: true}).click();
  await expect(page).toHaveURL(new RegExp(`/library/${first.id}/?$`));
  for (const collection of collections) {
    if (!new RegExp(`/library/${collection.id}/?$`).test(page.url())) {
      // The catalog's links lead to every collection.
      await page.getByRole('navigation', {name: 'Collections', exact: true}).getByRole('link', {name: `${collection.acronym} ${collection.count}`, exact: true}).click();
      await expect(page).toHaveURL(new RegExp(`/library/${collection.id}/?$`));
    }
    await expect(page.getByRole('heading', {level: 1, name: collection.title, exact: true})).toBeVisible();
    await expect(page).toHaveTitle(`${collection.title} · OPTLIB`);
    await expect(page.locator('.lib-intro p')).toHaveText(collection.form);
    const facts = page.locator('dl.lib-collection-facts');
    await expect(facts.locator('dt')).toHaveText(['Problems', 'File format']);
    await expect(facts.locator('dd').first()).toHaveText(String(collection.count));
    await expect(facts.locator('.lib-collection-files li')).toHaveText(collection.files.map(file => `${file.name} ${file.description}`));
    // The form in mathematical notation: the objective to minimize, each constraint and each domain, typeset.
    const formulation = (collection as Collection & {formulation: {constraints: unknown[]; domains: unknown[]}}).formulation;
    const model = page.getByRole('region', {name: 'Formulation', exact: true});
    await expect(model.locator('.lib-model-row')).toHaveCount(1 + formulation.constraints.length + formulation.domains.length);
    await expect(model.locator('.lib-model-expr .katex').first()).toBeVisible();
    await expect(model.locator('.lib-model-label .katex').first()).toContainText('min');
    await expect(model).toContainText('A problem that maximizes its objective takes this form with the objective negated.');
    const navigation = page.getByRole('navigation', {name: 'Collections', exact: true});
    await expect(navigation.getByRole('link')).toHaveText([`All problems ${library.entries.length}`,
      ...collections.map(item => `${item.acronym} ${item.count}`)]);
    await expect(navigation.locator('[aria-current="page"]')).toHaveText(`${collection.acronym} ${collection.count}`);
    const rows = page.locator('table.lib-problems tbody tr');
    if (collection.count) {
      // A collection's own problems, without a collection column; its level filter comes from the address too.
      await expect(rows).toHaveCount(collection.count);
      await expect(page.locator('table.lib-problems thead th')).toHaveText([/^Problem/, /^Class/, /^Level/, /^Source/]);
    } else {
      await expect(page.locator('table.lib-problems')).toHaveCount(0);
      await expect(page.locator('.lib-filters')).toHaveCount(0);
    }
  }
  await page.screenshot({path: join(screenshotDirectory, 'library-collection.png'), animations: 'disabled', fullPage: true});
  // On a phone the collection page and the homepage's collections table fit the viewport.
  await page.setViewportSize({width: 390, height: 844});
  await expect(page.getByRole('navigation', {name: 'Collections', exact: true})).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await page.screenshot({path: join(screenshotDirectory, 'library-collection-phone.png'), animations: 'disabled', fullPage: true});
  await page.goto('/');
  await expect(page.locator('table.lib-facts tbody tr')).toHaveCount(collections.length);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await page.screenshot({path: join(screenshotDirectory, 'library-home-phone.png'), animations: 'disabled', fullPage: true});
  await page.setViewportSize({width: 1512, height: 1100});
  const rated = collections.find(item => library.entries.some((entry: {collection: string; level?: {name: string} | null}) =>
    entry.collection === item.id && entry.level));
  if (rated) {
    const name = library.entries.find((entry: {collection: string; level?: {name: string} | null}) => entry.collection === rated.id && entry.level).level.name;
    await page.goto(`/library/${rated.id}?level=${name.toLowerCase()}`);
    await expect(page.locator('table.lib-problems tbody tr')).toHaveCount(library.entries.filter(
      (entry: {collection: string; level?: {name: string} | null}) => entry.collection === rated.id && entry.level?.name === name).length);
    await expect(page.getByRole('combobox', {name: /^Level/})).toHaveValue(name.toLowerCase());
  }
  // All problems: the catalog of every collection, with the same links.
  await page.getByRole('navigation', {name: 'Collections', exact: true}).getByRole('link', {name: `All problems ${library.entries.length}`, exact: true}).click();
  await expect(page).toHaveURL(/\/library\/?$/);
  await expect(page.getByRole('heading', {level: 1, name: 'Problems', exact: true})).toBeVisible();
  await expect(page.getByRole('navigation', {name: 'Collections', exact: true}).locator('[aria-current="page"]')).toHaveText(`All problems ${library.entries.length}`);
  await page.goto('/library/no-such-collection');
  await expect(page.getByRole('heading', {level: 1, name: 'No such collection', exact: true})).toBeVisible();
});

test('the Developers page lists each developer with the institution, and an email or a homepage only when one is set', async ({page}) => {
  await page.goto('/');
  await page.getByRole('navigation', {name: 'Product navigation', exact: true}).getByRole('link', {name: 'Developers', exact: true}).click();
  await expect(page).toHaveURL(/\/developers\/?$/);
  await expect(page.getByRole('heading', {level: 1, name: 'Developers', exact: true})).toBeVisible();
  await expect(page).toHaveTitle('Developers · OPTLIB');
  const people = page.getByRole('main').getByRole('list', {name: 'Developers', exact: true}).getByRole('listitem');
  await expect(people).toHaveCount(DEVELOPERS.length);
  for (const [at, person] of DEVELOPERS.entries()) {
    const item = people.nth(at);
    await expect(item).toContainText(person.name);
    await expect(item.getByRole('link', {name: person.institution.name, exact: true}))
      .toHaveAttribute('href', person.institution.url);
    const email = item.locator('a[href^="mailto:"]');
    if (person.email) await expect(email).toHaveAttribute('href', `mailto:${person.email}`);
    else await expect(email).toHaveCount(0);
    const homepage = item.getByRole('link', {name: person.name, exact: true});
    if (person.homepage) await expect(homepage).toHaveAttribute('href', person.homepage);
    else await expect(homepage).toHaveCount(0);
  }
  await page.reload();
  await expect(page.getByRole('heading', {level: 1, name: 'Developers', exact: true})).toBeVisible();
  await page.getByRole('contentinfo').getByRole('link', {name: 'Developers', exact: true}).click();
  await expect(page).toHaveURL(/\/developers\/?$/);
});

test('Usage explains the commands and each file, gives each model format its own page with its reference, and file names lead to it', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  const collections = library.collections as Collection[];
  await page.goto('/');
  await page.getByRole('contentinfo').getByRole('link', {name: 'Usage', exact: true}).click();
  await expect(page).toHaveURL(/\/usage\/?$/);
  await expect(page).toHaveTitle('Usage · OPTLIB');
  await expect(page.getByRole('heading', {level: 1, name: 'Usage', exact: true})).toBeVisible();
  // The header's Usage item leads here too and is marked current on the page and on each model format page.
  const header = page.getByRole('navigation', {name: 'Product navigation', exact: true}).getByRole('link', {name: 'Usage', exact: true});
  await expect(header).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('main')).toContainText('python library/generate.py air05 --describe');
  // How to generate instances, then the JSON files a reader works with: the instance data and a solution.
  await expect(page.locator('main section h2')).toHaveText(['Generate instances', 'data.json', 'solution.json', 'Add instances', 'AI agents']);
  await expect(page.locator('section#customize').getByRole('link', {name: 'Customize', exact: true})).toHaveAttribute('href', '/workflow');
  // The instruction a reader gives their agent, and the issue form for a request.
  await expect(page.locator('section#customize pre')).toContainText('Read https://optlib.org/contribute.txt and follow its steps');
  await expect(page.locator('section#customize').getByRole('link', {name: 'GitHub issue', exact: true}))
    .toHaveAttribute('href', 'https://github.com/optlib-org/optlib/issues/new?template=request-a-problem.yml');
  await expect(page.getByRole('heading', {level: 2, name: 'File formats', exact: true})).toBeVisible();
  // The contents column marks the section in view: the first at the top, the last at the end of the page.
  const contents = page.getByRole('navigation', {name: 'Usage contents', exact: true});
  await expect(contents.getByRole('link')).toHaveText(['Generate instances', 'File formats', 'Add instances', 'AI agents']);
  await expect(contents.getByRole('link', {name: 'Generate instances', exact: true})).toHaveAttribute('aria-current', 'true');
  await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
  await expect(contents.getByRole('link', {name: 'AI agents', exact: true})).toHaveAttribute('aria-current', 'true');
  await expect(contents).toBeInViewport();
  await page.evaluate(() => window.scrollTo(0, 0));
  // The agent skill: its install commands and the folder other agents copy.
  await expect(page.locator('section#agents li')).toHaveText(['optlib: using the library', 'optlib-workflow: running the AI workflow']);
  await expect(page.locator('section#agents pre')).toHaveText('/plugin marketplace add optlib-org/optlib\n/plugin install optlib@optlib');
  await expect(page.locator('section#agents').getByRole('link', {name: 'skills', exact: true}))
    .toHaveAttribute('href', 'https://github.com/optlib-org/optlib/tree/main/skills');
  await expect(page.locator('section#data-json')).toContainText('feasibility_witness');
  await expect(page.locator('section#solution-json pre')).toContainText('python generate.py --check instances/air05/seed_1 solution.json');
  const anchors = [...new Set(collections.flatMap(item => item.files.map(file => file.anchor)))];
  expect(anchors.sort()).toEqual(['dat-s', 'data-json', 'mps', 'qps']);
  const models = ['mps', 'qps', 'dat-s'];
  const pathOf = (anchor: string) => models.includes(anchor) ? `/usage/${anchor}` : `/usage#${anchor}`;
  // Each model format has its own page, which the model file's name leads to, and links the page that documents it in detail.
  for (const [anchor, href] of [['mps', 'https://lpsolve.sourceforge.net/5.5/mps-format.htm'], ['qps', 'https://doi.org/10.25561/95240'],
    ['dat-s', 'https://plato.asu.edu/ftp/sdpa_format.txt']]) {
    await page.getByRole('table', {name: 'File formats'}).getByRole('link', {name: `model.${anchor}`, exact: true}).click();
    await expect(page).toHaveURL(new RegExp(`/usage/${anchor}/?$`));
    await expect(page).toHaveTitle(`model.${anchor} · OPTLIB`);
    await expect(page.getByRole('heading', {level: 1, name: `model.${anchor}`, exact: true})).toBeVisible();
    await expect(header).toHaveAttribute('aria-current', 'page');
    // The page states the problem the file holds as typeset mathematics.
    await expect(page.locator(`section#${anchor} .lib-model-block .katex`).first()).toBeVisible();
    await expect(page.locator(`section#${anchor} a[target="_blank"]`)).toHaveAttribute('href', href);
    await page.getByRole('navigation', {name: 'Breadcrumb'}).getByRole('link', {name: 'Usage', exact: true}).click();
    await expect(page).toHaveURL(/\/usage\/?$/);
  }
  // A direct visit to a format page works too.
  await page.goto('/usage/dat-s');
  await expect(page.getByRole('heading', {level: 1, name: 'model.dat-s', exact: true})).toBeVisible();
  // The homepage's collections table and each collection's page link every file name to its section.
  await page.goto('/');
  const first = collections[0];
  const row = page.locator('table.lib-facts tbody tr').first();
  for (const file of first.files) {
    await expect(row.getByRole('link', {name: file.name, exact: true})).toHaveAttribute('href', pathOf(file.anchor));
  }
  const model = first.files[first.files.length - 1];
  await row.getByRole('link', {name: model.name, exact: true}).click();
  await expect(page).toHaveURL(new RegExp(`${pathOf(model.anchor)}/?$`));
  await expect(page.getByRole('heading', {level: 1, name: model.name, exact: true})).toBeVisible();
  const last = collections[collections.length - 1];
  await page.goto(`/library/${last.id}`);
  for (const file of last.files) {
    await expect(page.locator('.lib-collection-files').getByRole('link', {name: file.name, exact: true}))
      .toHaveAttribute('href', pathOf(file.anchor));
  }
});

test('a problem page lists the fields of its data and folds away its solution format and the check command', async ({page}) => {
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  type Field = {name: string; description: string};
  type Fielded = {collection: string; family: string; data_fields?: Field[]; solution_fields?: Field[]; checker?: boolean};
  const entries = library.entries as Fielded[];
  const entry = entries.find(item => item.data_fields?.length && item.solution_fields?.length && item.checker);
  expect(entry, 'an entry with data fields, solution fields and a checker').toBeTruthy();
  await page.goto(`/library/${entry!.collection}/${entry!.family}`);
  // The data fields stay folded until the reader opens them.
  const data = page.locator('details#data-fields');
  await expect(data).toHaveJSProperty('open', false);
  await expect(data.locator('summary h2')).toHaveText('Data fields');
  await expect(data.getByRole('table', {name: 'Data fields', exact: true})).toBeHidden();
  await data.locator('summary').click();
  const rows = data.getByRole('table', {name: 'Data fields', exact: true}).locator('tbody tr');
  await expect(rows).toHaveCount(entry!.data_fields!.length);
  await expect(rows.locator('th')).toHaveText(entry!.data_fields!.map(field => field.name));
  await expect(rows.first().locator('td')).toHaveText(entry!.data_fields![0].description);
  await expect(data.getByRole('link', {name: 'data.json', exact: true})).toHaveAttribute('href', '/usage#data-json');
  // The solution format and the check command stay folded until the reader opens them.
  const fold = page.locator('details#checking');
  await expect(fold).toHaveJSProperty('open', false);
  await expect(fold.locator('summary h2')).toHaveText('Checking a solution');
  await expect(fold.getByRole('table', {name: 'Solution fields', exact: true})).toBeHidden();
  await fold.locator('summary').click();
  await expect(fold).toHaveJSProperty('open', true);
  const solution = fold.getByRole('table', {name: 'Solution fields', exact: true}).locator('tbody tr');
  await expect(solution).toHaveCount(entry!.solution_fields!.length);
  await expect(solution.locator('th')).toHaveText(entry!.solution_fields!.map(field => field.name));
  await expect(fold.getByRole('link', {name: 'solution.json', exact: true})).toHaveAttribute('href', '/usage#solution-json');
  await expect(fold.locator('pre')).toHaveText(`python generate.py --check instances/${entry!.family}/seed_1 solution.json`);
  // An entry without a checker shows its solution format only.
  const unchecked = entries.find(item => item.solution_fields?.length && !item.checker);
  if (unchecked) {
    await page.goto(`/library/${unchecked.collection}/${unchecked.family}`);
    const folded = page.locator('details#checking');
    await expect(folded).toHaveJSProperty('open', false);
    await folded.locator('summary').click();
    await expect(folded.getByRole('table', {name: 'Solution fields', exact: true}).locator('tbody tr')).toHaveCount(unchecked.solution_fields!.length);
    await expect(folded.locator('pre')).toHaveCount(0);
  }
});

test('workflow stages explain the process and support keyboard exploration without starting a run', async ({page}) => {
  const unexpectedRequests:string[]=[];
  page.on('request',request=>{
    const path=new URL(request.url()).pathname;
    if(path.startsWith('/api/'))unexpectedRequests.push(path);
  });
  await page.goto('/workflow#workflow');
  const stages=page.getByRole('tablist',{name:'Workflow stages',exact:true});
  const panel=page.getByRole('tabpanel');
  const sources=stages.getByRole('tab',{name:'1 Find sources',exact:true});
  await expect(sources).toHaveAttribute('aria-selected','true');
  const details=panel.locator('details');
  const detailsToggle=details.locator('summary');
  await expect(details).toHaveJSProperty('open',false);
  await expect(panel.getByRole('heading',{name:'Input',exact:true})).not.toBeVisible();
  await expect(panel.getByRole('heading',{name:'What happens',exact:true})).not.toBeVisible();
  await expect(panel.getByRole('heading',{name:'Output',exact:true})).toBeVisible();
  await detailsToggle.focus();
  await page.keyboard.press('Enter');
  await expect(panel.getByRole('heading',{name:'Input',exact:true})).toBeVisible();
  await expect(panel.getByRole('heading',{name:'What happens',exact:true})).toBeVisible();
  await page.keyboard.press('Enter');
  await expect(details).toHaveJSProperty('open',false);
  await page.keyboard.press('Enter');
  await expect(details).toHaveJSProperty('open',true);
  const sourceText=await panel.innerText();
  await sources.focus();
  await page.keyboard.press('ArrowRight');
  const formulation=stages.getByRole('tab',{name:'2 Formulate the model',exact:true});
  await expect(formulation).toBeFocused();
  await expect(formulation).toHaveAttribute('aria-selected','true');
  await expect(details).toHaveJSProperty('open',false);
  await expect(panel).toContainText('specification.json');
  expect(await panel.innerText()).not.toBe(sourceText);
  await page.keyboard.press('End');
  await expect(stages.getByRole('tab',{name:'6 Publish and reuse',exact:true})).toBeFocused();
  await expect(panel).toContainText(/seed/i);
  await page.keyboard.press('Home');
  await expect(sources).toBeFocused();
  await expect(sources).toHaveAttribute('aria-selected','true');
  await stages.getByRole('tab',{name:'5 Generate and validate',exact:true}).click();
  await detailsToggle.click();
  await expect(details).toHaveJSProperty('open',true);
  await expect(panel).toContainText(/MPS/);
  await expect(panel).toContainText(/reproducib/i);
  const generator=stages.getByRole('tab',{name:'3 Write the generator',exact:true});
  await generator.click();
  await expect(generator).toHaveAttribute('aria-selected','true');
  await expect(generator).toBeFocused();
  await expect(details).toHaveJSProperty('open',false);
  await expect(panel).toContainText('generator.py');
  await expect(panel).toContainText('def generate_data(seed');
  for(const width of [390,320]){
    await page.setViewportSize({width,height:844});
    await page.goto('/workflow');
    await generator.click();
    await expect(generator).toHaveAttribute('aria-selected','true');
    await expect(generator).toBeFocused();
    await expect(generator).toBeInViewport();
    await expect(panel.getByRole('heading',{name:'Write the generator',exact:true})).toBeInViewport();
  }
  await expect(page.getByTestId('workspace-mode')).toHaveCount(0);
  expect(unexpectedRequests).toEqual([]);
});

test('verification loop replays recorded runs over every gate', async ({page}) => {
  await page.goto('/workflow#verification');
  const section=page.locator('#verification');
  await expect(section.getByRole('heading',{name:'Verification',exact:true})).toBeVisible();
  const scenarios=section.getByRole('group',{name:'Replay a run'});
  await expect(scenarios.getByRole('button')).toHaveCount(3);
  // With reduced motion the whole recorded path is shown at once.
  const first=section.getByRole('list',{name:'Recorded steps of air05'});
  await expect(first.getByRole('listitem')).toHaveCount(9);
  await expect(first.locator('[aria-current="step"]')).toContainText('Accepted');
  await expect(section.locator('.vl-node-accept')).toHaveClass(/current/);
  await expect(section.locator('.vl-node-difficulty')).toHaveCount(0);
  await scenarios.getByRole('button',{name:'Witness fails'}).click();
  await expect(scenarios.getByRole('button',{name:'Witness fails'})).toHaveAttribute('aria-pressed','true');
  const witness=section.getByRole('list',{name:'Recorded steps of rmatr100-p10'});
  await expect(witness.getByRole('listitem')).toHaveCount(7);
  await expect(section.getByRole('img')).toHaveAttribute('aria-label',/rmatr100-p10/);
  await witness.getByRole('button',{name:/Planted witness violates the model/}).click();
  await expect(witness.locator('[aria-current="step"]')).toContainText('Planted witness violates the model');
  await expect(section.locator('.vl-node-validate')).toHaveClass(/current failed/);
  await expect(section.locator('.vl-node-repair')).not.toHaveClass(/visited|current/);
  await page.setViewportSize({width:390,height:900});
  await expect(section.getByTestId('verification-diagram')).toBeVisible();
  expect(await page.evaluate(()=>document.documentElement.scrollWidth-document.documentElement.clientWidth)).toBeLessThanOrEqual(0);
});

test.describe('with motion', () => {
  test.use({contextOptions:{reducedMotion:'no-preference'}});
  test('verification loop plays the replay step by step', async ({page}) => {
    await page.goto('/workflow#verification');
    const section=page.locator('#verification');
    await section.getByTestId('verification-diagram').scrollIntoViewIfNeeded();
    await expect(section.getByTestId('verification-diagram')).toHaveAttribute('data-playing','true');
    const steps=section.getByRole('list',{name:'Recorded steps of air05'});
    await expect(steps.getByRole('listitem').first()).toHaveAttribute('aria-current','step');
    await expect(steps.getByRole('listitem').nth(1)).toHaveAttribute('aria-current','step',{timeout:6_000});
    await section.getByRole('button',{name:'Pause'}).click();
    await expect(section.getByTestId('verification-diagram')).toHaveAttribute('data-playing','false');
  });
});

test('without the local app the workspace prepares requests and points to the library', async ({page}) => {
  if (!showcaseURL) throw new Error('The browser QA runner must provide OPTLIB_QA_SHOWCASE_URL.');
  let liveRequests = 0;
  page.on('request', request => {if (new URL(request.url()).pathname.startsWith('/api/runs')) liveRequests++;});
  await page.goto(`${showcaseURL.replace(/\/$/, '')}/workspace/`);
  await expect(page.getByTestId('workspace-mode')).toContainText('No local app connected');
  await expect(page.getByTestId('demo-notice')).toContainText('No local app is connected.');
  await expect(page.getByRole('link', {name: 'Browse the library', exact: true})).toHaveAttribute('href', /\/library$/);
  await page.getByRole('button', {name: 'Results', exact: true}).click();
  await expect(page.getByText('Your runs will appear here.', {exact: true})).toBeVisible();
  expect(liveRequests).toBe(0);
});

test('GitHub Pages subpath supports deep links, reloads, and library downloads', async ({page}) => {
  if (!pagesURL) throw new Error('The browser QA runner must provide OPTLIB_QA_PAGES_URL.');
  const prefix = new URL(pagesURL).pathname.replace(/\/$/, '');
  const root = pagesURL.replace(/\/$/, '');
  const misplacedAssets: string[] = [];
  page.on('request', request => {
    const url = new URL(request.url());
    if (url.origin === new URL(pagesURL).origin && /\/(?:assets\/|openapi\.json|library\/)/.test(url.pathname)
        && !url.pathname.startsWith(prefix + '/')) misplacedAssets.push(url.pathname);
  });
  const library = JSON.parse(await readFile(new URL('../public/library/index.json', import.meta.url), 'utf8'));
  const first = library.entries[0];
  await page.goto(`${root}/library/${first.collection}/${first.family}/`);
  await expect(page.getByRole('heading', {level: 1, name: first.title})).toBeVisible();
  await page.reload();
  await expect(page.getByRole('heading', {level: 1, name: first.title})).toBeVisible();
  const bundle = page.waitForEvent('download');
  await page.getByRole('link', {name: `${first.family}.zip`, exact: true}).click();
  expect((await artifact(await bundle)).subarray(0, 2).toString('latin1')).toBe('PK');
  // A collection's page opens from the entry's breadcrumb, and another collection's from its own address.
  await page.getByRole('navigation', {name: 'Breadcrumb', exact: true}).getByRole('link').nth(1).click();
  await expect(page).toHaveURL(new RegExp(`${prefix}/library/${first.collection}/?$`));
  const other = (library.collections as Collection[]).filter(item => item.id !== first.collection).pop()!;
  await page.goto(`${root}/library/${other.id}/`);
  await expect(page.getByRole('heading', {level: 1, name: other.title, exact: true})).toBeVisible();
  await page.reload();
  await expect(page.locator('dl.lib-collection-facts dd').first()).toHaveText(String(other.count));
  await expect(page.getByRole('main')).toContainText(other.files[other.files.length - 1].name);
  await page.goto(`${root}/developers/`);
  await expect(page.getByRole('heading', {level: 1, name: 'Developers', exact: true})).toBeVisible();
  await page.goto(`${root}/docs/`);
  await expect(page.getByRole('main')).toContainText('results/product-runs/');
  await page.reload();
  await expect(page.getByRole('main')).toContainText('results/product-runs/');
  await customLink(page, 'Overview');
  await expect(page).toHaveURL(new RegExp(`${prefix}/workflow/?$`));
  await expect(page.getByRole('tablist', {name:'Workflow stages',exact:true})).toBeVisible();
  await page.getByRole('main').getByRole('link', {name: 'Quick Start', exact: true}).first().click();
  await expect(page).toHaveURL(new RegExp(`${prefix}/docs/?#quick-start$`));
  await page.getByRole('navigation', {name: 'Product navigation', exact: true}).getByRole('link', {name: 'Library', exact: true}).click();
  await expect(page).toHaveURL(new RegExp(`${prefix}/library/?$`));
  await page.reload();
  await expect(page.getByRole('main').getByRole('link', {name: first.title, exact: true}).first()).toBeVisible();
  expect(misplacedAssets).toEqual([]);
});

test('results expose downloads first and keep checks, source evidence, and event records available', async ({page}) => {
  const run={id:'results-qa',name:'Lot sizing batch',problem_title:'Capacitated lot sizing',family:'custom_milp',visualization:{kind:'generic'},mode:'run',state:'complete',created_at:'2026-11-07T12:00:00Z',seed_count:1,variables:12,constraints:9,can_reuse_generator:true};
  const validation={scope:'structural_and_numerical',structural_validation:'passed',reproducible_data:true,reproducible_model:true,distinct_models:true,mps_roundtrip:'passed',incumbent_validation:'passed',domain_validation:'not_available',source_alignment:'agent_reviewed'};
  const detail={run,events:[{stage:'agent_specification',time_utc:'2026-11-07T12:00:01Z'},{stage:'complete',time_utc:'2026-11-07T12:09:00Z'}],instances:[{seed:3,variables:12,constraints:9,objective:41,gap:0,status:'optimal',valid:true}],config:{problem:{title:run.problem_title,description:'Plan production lots under machine capacity.',source_urls:['https://papers.example.test/lot-sizing.pdf'],data_requirements:'',allow_synthetic_data:true,parameters:{}},seeds:[3],solve_time_limit:30},summary:{success:true,validation},source_registry:{sources:[{url:'https://papers.example.test/lot-sizing.pdf',title:'Lot sizing paper'}]},artifacts:['summary.json','bundle.zip']};
  const instance={data:{periods:3},solution:{values:{},objective:41,solver_status:'optimal',validation_status:'passed'},manifest:{dimensions:{variables:12,constraints:9},audit:{valid:true,objective:41,gap:0,solver_status:'optimal'},validation},visualization:{kind:'generic'}};
  await page.route('**/api/runs',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({runs:[run]})}));
  await page.route('**/api/runs/results-qa',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(detail)}));
  await page.route('**/api/runs/results-qa/instances/3',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(instance)}));
  await authenticate(page.context());await page.goto('/workspace');
  await page.getByRole('button', {name: 'Results', exact: true}).click();
  await expect(page.getByRole('tab', {name: 'Files', exact: true})).toHaveAttribute('aria-selected', 'true');
  await expect(page.getByRole('link', {name: /^MPS model/})).toHaveAttribute('href', /\/api\/runs\/results-qa\/artifacts\/.+\?seed=3$/);
  await expect(page.getByRole('link', {name: /^Input data/})).toBeVisible();
  await expect(page.getByRole('link', {name: /^Generator code/})).toBeVisible();
  await expect(page.getByRole('link', {name: /^Full bundle/})).toBeVisible();
  await page.getByRole('tab', {name: 'Checks', exact: true}).click();
  await expect(page.getByTestId('generic-validation')).toContainText('structural and numerical');
  await page.getByRole('tab', {name: 'Run details', exact: true}).click();
  await expect(page.getByText('Defining the model', {exact: true})).toBeVisible();
  await expect(page.getByText('Generator accepted', {exact: true})).toBeVisible();
  await page.getByText('Problem, sources and model details', {exact: true}).click();
  await expect(page.locator('a[href="https://papers.example.test/lot-sizing.pdf"]').first()).toBeVisible();
  await page.getByText('Technical record', {exact: true}).click();
  await expect(page.getByRole('tabpanel', {name: 'Run details', exact: true})).toContainText('"config"');
  await page.getByLabel('Search runs', {exact: true}).fill('does-not-exist-qa');
  await expect(page.getByText('No matching runs.', {exact: true})).toBeVisible();
  await page.getByLabel('Search runs', {exact: true}).fill('');
  await expect(page.getByRole('button', {name: /New problem Lot sizing batch/})).toBeVisible();
});

test('run builder exports the selected request without submitting a job', async ({page}) => {
  await openLive(page);
  let submissions = 0;
  page.on('request', request => {if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/runs') submissions++;});
  const dialog = await openBuilder(page);
  await dialog.getByLabel('Problem description', {exact: true}).fill('Generate capacitated lot-sizing MILPs with setup times over a planning horizon.');
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await dialog.getByText('Advanced settings', {exact: true}).click();
  await dialog.getByLabel('Run name', {exact: true}).fill('Browser request inspection');
  await dialog.getByLabel('Starting seed', {exact: true}).fill('20261130');
  await dialog.getByLabel('Instance count', {exact: true}).fill('2');
  await dialog.getByLabel('Solve limit (s)', {exact: true}).fill('45');
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await expect(dialog.getByRole('heading', {name: 'Review & run', exact: true})).toBeVisible();
  const pending = page.waitForEvent('download');
  await dialog.getByRole('button', {name: 'Download request', exact: true}).click();
  const download = await pending;
  const request = JSON.parse((await artifact(download)).toString('utf8'));
  expect(request.name).toBe('Browser request inspection');
  expect(request.mode).toBe('run');
  expect(request.seeds).toEqual([20261130, 20261131]);
  expect(request.problem.description).toContain('capacitated lot-sizing');
  expect(request).not.toHaveProperty('profile');
  expect(request.solve_time_limit).toBe(45);
  expect(submissions).toBe(0);
  await page.keyboard.press('Escape');
  await expect(dialog).not.toBeVisible();
});

test('provider configuration sends a secret only to the save endpoint and excludes it from exports and browser storage', async ({page}) => {
  await authenticate(page.context());
  const secret = 'qa-fake-secret-never-a-real-credential';
  const secretDestinations: string[] = [];
  page.on('request', request => {if (request.postData()?.includes(secret)) secretDestinations.push(new URL(request.url()).pathname);});
  const provider = {id: 'provider-qa', name: 'QA custom gateway', protocol: 'chat_completions',
    base_url: 'https://models.example.test/v1', model: 'research-model', has_api_key: true,
    max_output_tokens: 12000, json_mode: true, allow_no_auth: false};
  let saved: Record<string, unknown> | null = null;
  await page.route('**/api/providers', async route => {
    if (route.request().method() === 'POST') {
      saved = route.request().postDataJSON();
      await route.fulfill({status: 201, contentType: 'application/json', body: JSON.stringify({provider})});
    } else {
      await route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({providers: saved ? [provider] : []})});
    }
  });
  await page.goto('/providers');
  await page.getByLabel('Provider name', {exact: true}).fill(provider.name);
  await page.getByLabel('Protocol', {exact: true}).selectOption('anthropic_messages');
  await expect(page.getByLabel('Protocol', {exact: true})).toHaveValue('anthropic_messages');
  await page.getByLabel('Protocol', {exact: true}).selectOption('openai_responses');
  await expect(page.getByText('OPTLIB appends /responses.', {exact: false})).toBeVisible();
  await page.getByLabel('Protocol', {exact: true}).selectOption('claude_code');
  await expect(page.getByLabel('API base URL')).toHaveCount(0);
  await expect(page.locator('.provider-native-note code', {hasText: 'claude -p'})).toBeVisible();
  await page.getByLabel('Protocol', {exact: true}).selectOption('chat_completions');
  await page.getByLabel(/^API base URL/).fill(provider.base_url);
  await page.getByLabel('Model ID', {exact: true}).fill(provider.model);
  await page.getByLabel(/^API key/).fill(secret);
  await page.getByLabel('Maximum output tokens', {exact: true}).fill('12000');

  const pending = page.waitForEvent('download');
  await page.getByRole('button', {name: 'Export configuration', exact: true}).click();
  const exported = (await artifact(await pending)).toString('utf8');
  expect(exported).not.toContain(secret);
  expect(JSON.parse(exported)).toMatchObject({protocol: 'chat_completions', base_url: provider.base_url, model: provider.model});
  expect(saved).toBeNull();
  await page.getByRole('button', {name: 'Save provider', exact: true}).click();
  await expect.poll(() => saved).toMatchObject({name: provider.name, protocol: provider.protocol,
    base_url: provider.base_url, model: provider.model, api_key: secret});
  await expect(page.getByLabel(/^API key/)).toHaveValue('');
  const storage = await page.evaluate(() => JSON.stringify({local: Object.entries(localStorage), session: Object.entries(sessionStorage)}));
  expect(storage).not.toContain(secret);
  expect(secretDestinations).toEqual(['/api/providers']);
});

test('full workflow submits the selected custom provider without sending its credential in the run request', async ({page}) => {
  const provider = {id: 'provider-qa-selected', name: 'QA custom gateway', protocol: 'chat_completions',
    base_url: 'https://models.example.test/v1', model: 'research-model', has_api_key: true,
    max_output_tokens: 12000, json_mode: true, allow_no_auth: false};
  await page.route('**/api/providers', route => route.fulfill({status: 200, contentType: 'application/json', body: JSON.stringify({providers: [provider]})}));
  let submitted: Record<string, unknown> | null = null;
  await page.route('**/api/runs', async route => {
    if (route.request().method() !== 'POST') {await route.continue(); return;}
    submitted = route.request().postDataJSON();
    await route.fulfill({status: 409, contentType: 'application/json', body: JSON.stringify({error: 'QA request intercepted before scheduling.'})});
  });
  await openLive(page);
  const dialog = await openBuilder(page);
  await dialog.getByLabel('Problem description', {exact: true}).fill('Generate multi-depot vehicle routing MILPs with time windows.');
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await dialog.getByLabel('API provider', {exact: true}).selectOption(provider.id);
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await dialog.getByRole('button', {name: 'Launch run', exact: true}).click();
  await expect(dialog.getByRole('alert')).toContainText('QA request intercepted before scheduling.');
  expect(submitted).toMatchObject({mode: 'run', provider_id: provider.id});
  expect(submitted).not.toHaveProperty('api_key');
  expect(submitted).not.toHaveProperty('base_url');
  expect(submitted).not.toHaveProperty('model');
});

test('the static site prepares a request but cannot submit an actual run', async ({page}) => {
  if (!showcaseURL) throw new Error('The browser QA runner must provide OPTLIB_QA_SHOWCASE_URL.');
  let submissions = 0;
  page.on('request', request => {if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/runs') submissions++;});
  await page.goto(`${showcaseURL.replace(/\/$/, '')}/workspace/`);
  await expect(page.getByTestId('workspace-mode')).toContainText('No local app connected');
  await page.getByRole('button', {name: 'Create', exact: true}).click();
  await page.getByRole('button', {name: 'Create a request', exact: true}).click();
  const dialog = page.getByRole('dialog', {name: 'Generate instances', exact: true});
  await dialog.getByLabel('Problem description', {exact: true}).fill('Generate multi-stage production planning MILP instances with shared machine capacity.');
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await expect(dialog.getByRole('button', {name: 'Launch run', exact: true})).toHaveCount(0);
  await expect(dialog.getByRole('link', {name: 'Set up local app', exact: true})).toBeVisible();
  const pending = page.waitForEvent('download');
  await dialog.getByRole('button', {name: 'Download request', exact: true}).click();
  const request = JSON.parse((await artifact(await pending)).toString('utf8'));
  expect(request.seeds).toEqual([20261110]);
  expect(request.problem.description).toContain('multi-stage production planning');
  expect(request).not.toHaveProperty('profile');
  expect(submissions).toBe(0);
  await page.goto(`${showcaseURL.replace(/\/$/, '')}/providers/`);
  await expect(page.getByText('Public configuration preview', {exact: true})).toBeVisible();
  await expect(page.getByLabel(/^API key/)).toBeDisabled();
  await expect(page.getByRole('button', {name: 'Save provider', exact: true})).toBeDisabled();
});

test('connection loss remains an explicit live-workspace error', async ({page}) => {
  await openLive(page);
  await page.route('**/api/health', route => route.fulfill({status: 503, contentType: 'application/json', body: '{"error":"QA connection interruption"}'}));
  await page.getByRole('button', {name: 'Refresh workspace', exact: true}).click();
  await expect(page.getByRole('alert')).toContainText('Connection to your local workspace was lost');
  await expect(page.getByTestId('workspace-mode')).toContainText(/connected/i);
  await expect(page.getByRole('button', {name: 'Create a request', exact: true})).toHaveCount(0);
});

for (const state of ['failed', 'interrupted']) {
  test(`${state} runs retain cleanup controls and allow retrying a failed cancellation`, async ({page}) => {
    let canCancel = true;
    let attempts = 0;
    let authenticatedWrite = false;
    const run = () => ({id:'cleanup-qa',name:'Stopped run with remaining compute',family:'custom_milp',
      visualization:{kind:'generic'},mode:'run',state,seed_count:0,can_cancel:canCancel});
    await page.route('**/api/runs', route => route.fulfill({status:200,contentType:'application/json',
      body:JSON.stringify({runs:[run()]})}));
    await page.route('**/api/runs/cleanup-qa', route => route.fulfill({status:200,contentType:'application/json',
      body:JSON.stringify({run:run(),events:[{stage:'failed',error:'The worker stopped with a remaining job.'}],instances:[],summary:{success:false}})}));
    await page.route('**/api/runs/cleanup-qa/cancel', route => {
      attempts++;
      authenticatedWrite = route.request().method() === 'POST' && Boolean(route.request().headers()['x-factory-token']);
      if (attempts === 1) return route.fulfill({status:500,contentType:'application/json',
        body:'{"error":"Compute cancellation failed. Retry cleanup."}'});
      canCancel = false;
      return route.fulfill({status:200,contentType:'application/json',body:'{"cancelled":true}'});
    });
    await openLive(page);
    await page.getByRole('button',{name:'Results',exact:true}).click();
    await expect(page.getByText('This run stopped.',{exact:true})).toBeVisible();
    const stop = page.getByRole('button',{name:'Stop run',exact:true});
    await stop.click();
    await expect(page.getByRole('status')).toContainText('Compute cancellation failed. Retry cleanup.');
    await expect(stop).toBeEnabled();
    await stop.click();
    await expect(stop).toHaveCount(0);
    expect(attempts).toBe(2);
    expect(authenticatedWrite).toBe(true);
  });
}

test('a missing AI provider gives an actionable next step while preserving a downloadable request', async ({page}) => {
  await page.route('**/api/providers', route => route.fulfill({status:200,contentType:'application/json',body:'{"providers":[]}'}));
  await openLive(page);
  const dialog = await openBuilder(page);
  await dialog.getByLabel('Problem description', {exact:true}).fill('Generate multi-period power unit commitment MILPs with minimum up/down times and ramp limits.');
  await dialog.getByRole('button', {name:'Continue',exact:true}).click();
  await expect(dialog.getByRole('link', {name:'Add provider',exact:true})).toHaveAttribute('href','/providers');
  await dialog.getByRole('button', {name:'Continue',exact:true}).click();
  await expect(dialog.getByRole('heading', {name:'Review & run',exact:true})).toBeVisible();
  await expect(dialog.getByRole('link', {name:'Add provider',exact:true})).toBeVisible();
  await expect(dialog.getByRole('button', {name:'Launch run',exact:true})).toHaveCount(0);
  const pending = page.waitForEvent('download');
  await dialog.getByRole('button', {name:'Download request',exact:true}).click();
  const request = JSON.parse((await artifact(await pending)).toString('utf8'));
  expect(request.problem.description).toContain('unit commitment');
  expect(request).not.toHaveProperty('provider_id');
});

test('adding a provider in another tab preserves the problem and refreshes the model choice', async ({page}) => {
  const provider = {id:'provider-added-later',name:'New model connection',protocol:'chat_completions',
    base_url:'https://models.example.test/v1',model:'planning-model',has_api_key:true,max_output_tokens:8192,json_mode:true};
  let available = false;
  await page.route('**/api/providers', route => route.fulfill({status:200,contentType:'application/json',
    body:JSON.stringify({providers:available?[provider]:[]})}));
  await page.route('**/api/health', async route => {
    const response = await route.fetch();
    const health = await response.json();
    await route.fulfill({response,json:{...health,api_available:available}});
  });
  await openLive(page);
  const dialog = await openBuilder(page);
  const description = 'Generate capacitated multi-facility production planning MILPs with inventory carryover and demand uncertainty.';
  await dialog.getByLabel('Problem description',{exact:true}).fill(description);
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  const providerLink = dialog.getByRole('link',{name:'Add provider',exact:true});
  await expect(providerLink).toHaveAttribute('target','_blank');
  const pendingPopup = page.context().waitForEvent('page');
  await providerLink.click();
  const popup = await pendingPopup;
  await expect(popup).toHaveURL(/\/providers\/?$/);
  await popup.close();
  available = true;
  await dialog.getByRole('button',{name:'Refresh providers',exact:true}).click();
  await expect(dialog.getByLabel('API provider',{exact:true})).toHaveValue(provider.id);
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await expect(dialog).toContainText(description);
  await expect(dialog).toContainText(provider.name);
  await expect(dialog.getByRole('button',{name:'Launch run',exact:true})).toBeEnabled();
});

test('mobile layout fits the viewport and keeps run controls usable', async ({page}) => {
  await page.setViewportSize({width: 390, height: 844});
  await openLive(page);
  const themeControl=page.getByRole('button',{name:'Switch to light mode',exact:true});
  await expect(themeControl).toBeInViewport();
  await expect(page.getByRole('link',{name:'GitHub repository optlib-org/optlib',exact:true})).toBeInViewport();
  await themeControl.click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
  await mkdir(screenshotDirectory, {recursive: true});
  await page.screenshot({path: join(screenshotDirectory, 'mobile.png'), animations: 'disabled'});
  const dialog = await openBuilder(page);
  await expect(dialog.getByRole('heading', {name: 'Describe your problem', exact: true})).toBeVisible();
  await dialog.getByLabel('Problem description', {exact: true}).fill('Generate assembly scheduling MILP instances with precedence and machine capacity.');
  const dialogOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(dialogOverflow).toBeLessThanOrEqual(1);
  await dialog.getByRole('button', {name: 'Continue', exact: true}).click();
  await expect(dialog.getByRole('heading', {name: 'Choose provider & instance count', exact: true})).toBeVisible();
  await expect(dialog.getByLabel('Problem description', {exact: true})).toHaveCount(0);
  await dialog.getByRole('button', {name: 'Back', exact: true}).click();
  await expect(dialog.getByLabel('Problem description', {exact: true})).toHaveValue(/assembly scheduling/);
  await dialog.getByRole('button', {name: 'Close run builder', exact: true}).click();
  await expect(dialog).not.toBeVisible();
  await expect(page.getByRole('button', {name: 'New problem', exact: true})).toBeFocused();
});


test('custom problem is the default and submits a user-defined task without mining assumptions', async ({page}) => {
  const provider = {id:'custom-task-provider',name:'Custom task API',protocol:'chat_completions',base_url:'https://models.example.test/v1',model:'research-model',has_api_key:true,max_output_tokens:8192,json_mode:true};
  await page.route('**/api/providers', route => route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({providers:[provider]})}));
  let submitted:Record<string,unknown>|null=null;
  await page.route('**/api/runs', async route => {if(route.request().method()!=='POST'){await route.continue();return;}submitted=route.request().postDataJSON();await route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({error:'Custom task intercepted before scheduling.'})});});
  await openLive(page);
  const dialog = await openBuilder(page);
  await expect(dialog.getByRole('heading',{name:'Describe your problem',exact:true})).toBeVisible();
  await expect(dialog.getByLabel('Periods',{exact:true})).toHaveCount(0);
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await expect(dialog.getByRole('alert')).toContainText('Describe the optimization problem');
  await dialog.getByLabel('Problem description',{exact:true}).fill('Generate resource-constrained assembly scheduling MILPs with precedence, machine assignments, and completion-time costs.');
  await dialog.getByLabel('Source URLs (optional)',{exact:true}).fill('https://papers.example.test/assembly.pdf\nhttps://miplib.zib.de/instance_details_assembly.html');
  await dialog.getByText('More problem details',{exact:true}).click();
  await dialog.getByLabel('Problem title (optional)',{exact:true}).fill('Resource-constrained assembly scheduling');
  await dialog.getByLabel('Data requirements (optional)',{exact:true}).fill('Use source demand data and vary machine calendars with explicit assumptions.');
  await dialog.getByLabel('Allow synthetic data when source data are unavailable',{exact:true}).uncheck();
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await dialog.getByText('Advanced settings',{exact:true}).click();
  await dialog.getByLabel('Run name',{exact:true}).fill('Unregistered assembly scheduling');
  await dialog.getByLabel('Problem parameters',{exact:true}).fill('[]');
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await expect(dialog.getByRole('alert')).toContainText('must be a JSON object');
  await dialog.getByLabel('Problem parameters',{exact:true}).fill('{"machines": 3, "jobs": 12}');
  await dialog.getByLabel('Starting seed',{exact:true}).fill('71');
  await dialog.getByLabel('Instance count',{exact:true}).fill('2');
  await dialog.getByLabel('API provider',{exact:true}).selectOption(provider.id);
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await expect(dialog.getByRole('heading',{name:'Review & run',exact:true})).toBeVisible();
  await expect(dialog).toContainText('Resource-constrained assembly scheduling');
  await expect(dialog).toContainText(provider.name);
  const pending=page.waitForEvent('download');
  await dialog.getByRole('button',{name:'Download request',exact:true}).click();
  const exported=JSON.parse((await artifact(await pending)).toString('utf8'));
  expect(exported).toMatchObject({name:'Unregistered assembly scheduling',mode:'run',provider_id:provider.id,seeds:[71,72],problem:{title:'Resource-constrained assembly scheduling',source_urls:['https://papers.example.test/assembly.pdf','https://miplib.zib.de/instance_details_assembly.html'],allow_synthetic_data:false,parameters:{machines:3,jobs:12}}});
  expect(exported).not.toHaveProperty('profile');
  expect(submitted).toBeNull();
  await dialog.getByRole('button',{name:'Launch run',exact:true}).click();
  await expect(dialog.getByRole('alert')).toContainText('Custom task intercepted');
  expect(submitted).toEqual(exported);
});

test('generic results display actual validation scope and reuse an accepted generator without mining data', async ({page}) => {
  const runtimeErrors:string[]=[];
  page.on('pageerror',error=>runtimeErrors.push(error.message));
  const run={id:'custom-qa',name:'Assembly scheduling experiment',problem_title:'Resource-constrained assembly scheduling',family:'custom_milp',visualization:{kind:'generic'},mode:'run',state:'complete',created_at:'2026-11-07T12:00:00Z',seed_count:1,variables:4,constraints:6,can_reuse_generator:true};
  const validation={scope:'structural_and_numerical',structural_validation:'passed',reproducible_data:true,reproducible_model:true,distinct_models:true,mps_roundtrip:'passed',incumbent_validation:'passed',domain_validation:'not_available',source_alignment:'agent_reviewed'};
  const detail={run,events:[{stage:'agent_specification',time_utc:'2026-11-07T12:00:01Z'}],instances:[{seed:7,variables:4,constraints:6,objective:18,gap:0,status:'optimal',valid:true}],config:{problem:{title:run.problem_title,description:'Schedule assembly jobs with precedence and machine capacity constraints.',source_urls:['https://papers.example.test/assembly.pdf'],data_requirements:'Preserve precedence and vary durations.',allow_synthetic_data:true,parameters:{jobs:2,machines:2}},seeds:[7],solve_time_limit:30},summary:{success:true,validation},specification:{variables:'Binary machine assignments',objective:'Minimize completion costs'},source_registry:{sources:[{url:'https://papers.example.test/assembly.pdf',title:'Assembly scheduling paper'}]},artifacts:['specification.json','source_registry.json','summary.json','bundle.zip']};
  const instance={data:{jobs:[{id:0,duration:3},{id:1,duration:4}],machines:2},solution:{values:{assign_0_0:1,assign_1_1:1},objective:18,solver_status:'optimal',validation_status:'passed'},manifest:{dimensions:{variables:4,constraints:6},audit:{valid:true,objective:18,gap:0,solver_status:'optimal'},validation},visualization:{kind:'generic'}};
  let submitted:Record<string,unknown>|null=null;
  await page.route('**/api/runs',async route=>{if(route.request().method()==='POST'){submitted=route.request().postDataJSON();await route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({error:'Reuse intercepted before scheduling.'})});}else await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({runs:[run]})});});
  await page.route('**/api/runs/custom-qa',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(detail)}));
  await page.route('**/api/runs/custom-qa/instances/7',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(instance)}));
  await authenticate(page.context());await page.goto('/workspace');
  await page.getByRole('button',{name:'Results',exact:true}).click();
  await expect(page.getByRole('region',{name:'Selected instance metrics'})).toContainText('Variables');
  await page.getByText('Preview input data',{exact:true}).click();
  await expect(page.getByRole('tabpanel',{name:'Files',exact:true})).toContainText('"duration": 3');
  await page.getByRole('tab',{name:'Checks',exact:true}).click();
  await expect(page.getByTestId('generic-validation')).toContainText('Not available');
  await expect(page.getByTestId('generic-validation')).toContainText('Agent reviewed');
  await expect(page.getByTestId('generic-validation')).toContainText('structural and numerical');
  await expect(page.getByText('Exhaustive tiny-fixture feasibility and objective',{exact:true})).toHaveCount(0);
  await page.getByRole('tab',{name:'Run details',exact:true}).click();
  await expect(page.getByText('Defining the model',{exact:true})).toBeVisible();
  await page.getByText('Problem, sources and model details',{exact:true}).click();
  await expect(page.getByTestId('generic-result')).toContainText(run.problem_title);
  await expect(page.getByTestId('generic-result')).toContainText('Schedule assembly jobs');
  await expect(page.locator('a[href="https://papers.example.test/assembly.pdf"]').first()).toBeVisible();
  await expect(page.locator('a[href="https://doi.org/10.1016/j.cor.2009.12.008"]')).toHaveCount(0);
  await page.getByRole('tab',{name:'Files',exact:true}).click();
  await page.getByRole('button',{name:'Generate more instances',exact:true}).click();
  const dialog=page.getByRole('dialog',{name:'Generate instances',exact:true});
  await expect(dialog.getByRole('heading',{name:'Reuse a generator',exact:true})).toBeVisible();
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await expect(dialog.getByLabel('API provider',{exact:true})).toHaveCount(0);
  await dialog.getByText('Advanced settings',{exact:true}).click();
  await dialog.getByLabel('Starting seed',{exact:true}).fill('101');
  await dialog.getByRole('button',{name:'Continue',exact:true}).click();
  await dialog.getByRole('button',{name:'Launch run',exact:true}).click();
  await expect(dialog.getByRole('alert')).toContainText('Reuse intercepted');
  expect(submitted).toMatchObject({mode:'generate',generator_run_id:run.id,seeds:[101]});
  for(const key of ['problem','profile','provider_id','api_key'])expect(submitted).not.toHaveProperty(key);
  expect(runtimeErrors).toEqual([]);
});

test('a published run lists its publish steps and opens its page as the library shows entries', async ({page}) => {
  const runtimeErrors:string[]=[];
  page.on('pageerror',error=>runtimeErrors.push(error.message));
  const library=JSON.parse(await readFile(new URL('../public/library/index.json',import.meta.url),'utf8'));
  const entry=library.entries.find((item:{family:string})=>item.family==='air05');
  const patterns=await readFile(new URL('../public/library/milp/air05/patterns.json',import.meta.url),'utf8');
  const run={id:'published-qa',name:'Crew pairing',problem_title:'Airline crew scheduling',family:'custom_milp',visualization:{kind:'generic'},mode:'run',state:'complete',created_at:'2026-11-18T12:00:00Z',seed_count:1,variables:850,constraints:426};
  const steps=['entry','data_rules','formulation','defaults','scale','sizes','reference','page'].map(step=>({step,status:step==='reference'?'skipped':'done',detail:step==='defaults'?'850 variables, median 14 s with scip':null}));
  const detail={run,events:[{stage:'complete',time_utc:'2026-11-18T12:30:00Z'},{stage:'published',time_utc:'2026-11-18T13:10:00Z'}],
    instances:[{seed:1,variables:850,constraints:426,objective:1,gap:0,status:'optimal',valid:true}],config:{problem:{title:run.problem_title,description:'Crew pairing.',source_urls:[],data_requirements:'',allow_synthetic_data:true,parameters:{}},seeds:[1]},
    summary:{success:true},artifacts:['summary.json'],published:{steps,entry}};
  const instance={data:{},solution:{objective:1,solver_status:'optimal'},manifest:{dimensions:{variables:850,constraints:426}},visualization:{kind:'generic'}};
  await page.route('**/api/runs',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({runs:[run]})}));
  await page.route('**/api/runs/published-qa',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(detail)}));
  await page.route('**/api/runs/published-qa/instances/1',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(instance)}));
  await page.route('**/api/runs/published-qa/artifacts/patterns.json',route=>route.fulfill({status:200,contentType:'application/json',body:patterns}));
  await authenticate(page.context());await page.goto('/workspace');
  await page.getByRole('button',{name:'Results',exact:true}).click();
  const published=page.getByRole('region',{name:'Published generator'});
  await expect(published.getByRole('listitem')).toHaveCount(8);
  await expect(published).toContainText('Defaults search');
  await expect(published).toContainText('850 variables, median 14 s with scip');
  await expect(published.getByRole('link',{name:'air05.zip'})).toHaveAttribute('href','/api/runs/published-qa/artifacts/library.zip');
  await expect(page.getByRole('list',{name:'Run progress'}).getByRole('listitem')).toHaveCount(6);
  await published.getByRole('link',{name:/Open the page/}).click();
  await expect(page).toHaveURL(/\/workspace\/entry\?run=published-qa$/);
  await expect(page.getByRole('navigation',{name:'Breadcrumb'})).toContainText('Workspace');
  await expect(page.getByRole('navigation',{name:'Breadcrumb'})).toContainText('air05');
  await expect(page.getByRole('heading',{level:1,name:entry.title})).toBeVisible();
  await expect(page.locator('main h2')).toHaveText(['Description','Formulation','Scale','Generate instances','Parameters','Data fields','Checking a solution']);
  await expect(page.getByRole('region',{name:'Generate instances'}).getByRole('link',{name:'air05.zip'})).toHaveAttribute('href','/api/runs/published-qa/artifacts/library.zip');
  await expect(page.locator('.lib-scale .lib-pattern svg')).toHaveAttribute('aria-label',/nonzeros/);
  expect(runtimeErrors).toEqual([]);
});

test('appearance follows the system until an explicit theme is chosen and preserves that choice across routes', async ({page}) => {
  await page.emulateMedia({colorScheme:'light'});
  await page.goto('/');
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  expect(await page.evaluate(()=>localStorage.getItem('optlib-theme'))).toBeNull();
  await page.emulateMedia({colorScheme:'dark'});
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await page.getByRole('button',{name:'Switch to light mode',exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  expect(await page.evaluate(()=>localStorage.getItem('optlib-theme'))).toBe('light');
  await customLink(page,'Documentation');
  await expect(page.getByRole('heading',{level:1,name:'Documentation',exact:true})).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  await page.reload();
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  await page.emulateMedia({colorScheme:'light'});
  await page.emulateMedia({colorScheme:'dark'});
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
});

for(const theme of ['light','dark'] as const){
  test(`${theme} appearance keeps provider drafts and the problem wizard usable`, async ({page}) => {
    const runtimeErrors:string[]=[];
    page.on('pageerror',error=>runtimeErrors.push(error.message));
    await page.emulateMedia({colorScheme:theme});
    await authenticate(page.context());
    await page.goto('/providers');
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
    await expect(page.getByLabel(/^API key/)).toBeEnabled();
    await page.getByLabel('Provider name',{exact:true}).fill('Appearance draft');
    await page.getByLabel(/^API base URL/).fill('https://models.example.test/v1');
    await page.getByLabel('Model ID',{exact:true}).fill('model-for-draft');
    const other=theme==='light'?'dark':'light';
    await page.getByRole('button',{name:`Switch to ${other} mode`,exact:true}).click();
    await expect(page.locator('html')).toHaveAttribute('data-theme',other);
    await expect(page.getByLabel('Provider name',{exact:true})).toHaveValue('Appearance draft');
    await expect(page.getByLabel(/^API base URL/)).toHaveValue('https://models.example.test/v1');
    await page.getByRole('button',{name:`Switch to ${theme} mode`,exact:true}).click();
    await page.goto('/workspace');
    await expect(page.getByRole('heading',{level:1,name:'Start a workflow'})).toBeVisible();
    const dialog=await openBuilder(page);
    const description='Generate workforce allocation MILPs with coverage constraints and shift availability.';
    await dialog.getByLabel('Problem description',{exact:true}).fill(description);
    await dialog.getByRole('button',{name:'Continue',exact:true}).click();
    await dialog.getByLabel('Instance count',{exact:true}).fill('2');
    await dialog.getByRole('button',{name:'Continue',exact:true}).click();
    await expect(dialog).toContainText(description);
    await expect(dialog.getByRole('heading',{name:'Review & run',exact:true})).toBeVisible();
    await expect(page.locator('html')).toHaveAttribute('data-theme',theme);
    await dialog.getByRole('button',{name:'Back',exact:true}).click();
    await expect(dialog.getByLabel('Instance count',{exact:true})).toHaveValue('2');
    await dialog.getByRole('button',{name:'Close run builder',exact:true}).click();
    await expect(page.getByRole('button',{name:'New problem',exact:true})).toBeFocused();
    const overflow=await page.evaluate(()=>document.documentElement.scrollWidth-window.innerWidth);
    expect(overflow).toBeLessThanOrEqual(1);
    expect(runtimeErrors).toEqual([]);
  });
}

test('decorative motion is real and follows the system reduced-motion setting', async ({page}) => {
  const unexpectedRequests:string[]=[];
  page.on('request',request=>{const path=new URL(request.url()).pathname;if(path.startsWith('/api/'))unexpectedRequests.push(path);});
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.goto('/workflow');
  await expect(page.locator('html')).toHaveAttribute('data-motion','full');
  const scene=page.getByTestId('workflow-visual');
  await scene.scrollIntoViewIfNeeded();
  await expect(scene).toBeInViewport();
  await expect(scene).toHaveAttribute('data-active','true');
  const beam=scene.locator('.lp-beam');
  const position=()=>beam.evaluate(element=>getComputedStyle(element).transform);
  const before=await position();
  await expect.poll(position).not.toBe(before);
  await page.emulateMedia({reducedMotion:'reduce'});
  await expect(page.locator('html')).toHaveAttribute('data-motion','reduced');
  await expect(scene).toHaveAttribute('data-active','false');
  const paused=await position();
  await page.waitForTimeout(180);
  expect(await position()).toBe(paused);
  await page.emulateMedia({reducedMotion:'no-preference'});
  await expect(page.locator('html')).toHaveAttribute('data-motion','full');
  // The header holds no motion control; beside the theme switch it links to the repository.
  const header=page.getByRole('banner');
  await expect(header.getByRole('button',{name:/animations/i})).toHaveCount(0);
  await expect(header.getByRole('link',{name:'GitHub repository optlib-org/optlib',exact:true}))
    .toHaveAttribute('href','https://github.com/optlib-org/optlib');
  expect(unexpectedRequests).toEqual([]);
});

test('appearance controls remain usable when browser preference storage is unavailable', async ({page}) => {
  const errors:string[]=[];
  page.on('pageerror',error=>errors.push(error.message));
  await page.emulateMedia({colorScheme:'light',reducedMotion:'no-preference'});
  await page.addInitScript(()=>{
    Storage.prototype.getItem=function(){throw new DOMException('Storage blocked','SecurityError');};
    Storage.prototype.setItem=function(){throw new DOMException('Storage blocked','SecurityError');};
  });
  await page.goto('/workflow');
  await expect(page.locator('html')).toHaveAttribute('data-theme','light');
  await page.getByRole('button',{name:'Switch to dark mode',exact:true}).click();
  await expect(page.locator('html')).toHaveAttribute('data-theme','dark');
  await page.emulateMedia({reducedMotion:'reduce'});
  await expect(page.locator('html')).toHaveAttribute('data-motion','reduced');
  await expect(page.getByRole('tablist',{name:'Workflow stages',exact:true})).toBeVisible();
  expect(errors).toEqual([]);
});

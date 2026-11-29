// The verify benchmark V1 (run 2026-11-28). Everything /benchmark/verify/ shows is read at build time
// from bench/verify-v1/: the kit as it ran (kit/) and the files its collect step wrote (results/).
// bench/README.md says where each file comes from; nothing here is typed by hand, and the build
// fails if results.md and results.json, both written by the kit's collect step, disagree.
const files = import.meta.glob<string>(
  ['../../bench/verify-v1/results/*.{md,txt,json}', '../../bench/verify-v1/kit/{README.md,build_fixture.py}'],
  { query: '?raw', import: 'default', eager: true },
);

function file(name: string): string {
  const hit = Object.entries(files).find(([path]) => path.endsWith(`/bench/verify-v1/${name}`));
  if (!hit) throw new Error(`no file bench/verify-v1/${name}`);
  return hit[1];
}

export const benchRepo = 'https://github.com/memprove/memprove.github.io';
export const kitUrl = `${benchRepo}/tree/main/bench/verify-v1/kit`;
export const resultsUrl = `${benchRepo}/tree/main/bench/verify-v1/results`;
export const resultsMdUrl = `${benchRepo}/blob/main/bench/verify-v1/results/results.md`;
export const sessionsUrl = `${benchRepo}/blob/main/bench/verify-v1/results/results.json`;
export const hooksUrl = `${benchRepo}/blob/main/bench/verify-v1/results/hooks.json`;

export type Cell = { passed: number; of: number };
export type Comparison = { a: string; b: string; kind: string; pairs: number; aOnly: number; bOnly: number; verdict: string; p: string };
export type ModelResult = {
  model: string;
  arms: string[];
  tasks: { task: string; kind: string; cells: Cell[] }[];
  kinds: { kind: string; cells: Cell[] }[];
  cost: string[];
  turns: string[];
  /** Sessions in which the agent ran `make check` (or the lint) itself, read from its transcript. */
  ran: Cell[];
  /** Sessions the Stop hook held back at least once, and how many of those passed in the end. */
  held: { held: number; passed: number }[];
  comparisons: Comparison[];
};

const cells = (row: string[]): Cell[] =>
  row.map((c) => {
    const m = c.match(/^(\d+)\/(\d+)$/);
    if (!m) throw new Error(`bench/verify-v1/results/results.md: "${c}" is not passed/trials`);
    return { passed: Number(m[1]), of: Number(m[2]) };
  });

/** One `## <model>` section of results.md: the pass table, then the comparison. */
function parseModel(section: string): ModelResult {
  const [head, ...lines] = section.split('\n');
  const model = head.trim();
  const rows = lines
    .filter((l) => l.startsWith('| '))
    .map((l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim()));
  const header = rows.find((r) => r[0] === 'task');
  if (!header) throw new Error(`results.md, ${model}: no task table`);
  const arms = header.slice(2);
  const res: ModelResult = { model, arms, tasks: [], kinds: [], cost: [], turns: [], ran: [], held: [], comparisons: [] };
  for (const r of rows) {
    if (r[0] === 'task' || r[0] === 'comparison') continue;
    const all = r[0].match(/^\*\*all (.+)\*\*$/);
    if (all) res.kinds.push({ kind: all[1], cells: cells(r.slice(2)) });
    else if (r[0] === 'mean cost per trial (USD)') res.cost = r.slice(2);
    else if (r[0] === 'mean turns per trial') res.turns = r.slice(2);
    else if (r[0] === 'trials where the agent ran the checks itself') res.ran = cells(r.slice(2));
    else if (r[0] === 'trials the Stop hook held back (of them passed)')
      res.held = r.slice(2).map((c) => {
        const m = c.match(/^(\d+) \((\d+)\)$/);
        if (!m) throw new Error(`results.md, ${model}: cannot read "${c}" as held (passed)`);
        return { held: Number(m[1]), passed: Number(m[2]) };
      });
    else if (r.length === 6) {
      const [ab, kind, pairs, aOnly, bOnly, verdict] = r;
      const [a, b] = ab.split(' vs ');
      const v = verdict.match(/^(.*) \(p ([\d.]+) \/ [\d.]+\)$/);
      if (!v) throw new Error(`results.md, ${model}: cannot read the verdict "${verdict}"`);
      res.comparisons.push({ a, b, kind, pairs: Number(pairs), aOnly: Number(aOnly), bOnly: Number(bOnly), verdict: v[1], p: v[2] });
    } else res.tasks.push({ task: r[0], kind: r[1], cells: cells(r.slice(2)) });
  }
  if (
    res.tasks.length !== 6 ||
    res.kinds.length !== 2 ||
    res.comparisons.length !== 1 ||
    res.cost.length !== arms.length ||
    res.ran.length !== arms.length ||
    res.held.length !== arms.length
  )
    throw new Error(`results.md, ${model}: expected 6 tasks, 2 kinds, 1 comparison, and a cost, a ran and a held count per arm`);
  return res;
}

const resultsMd = file('results/results.md');
export const models: ModelResult[] = resultsMd.split('\n## ').slice(1).map(parseModel);

const total = resultsMd.match(/^Trials: (\d+); spent: ([\d.]+) USD/m);
if (!total) throw new Error('results.md: no "Trials: …; spent: … USD" line');
export const trials = Number(total[1]);
export const spent = `$${total[2]}`;

/** Every session as results.json records it (collect.py wrote results.md from the same records). */
type Session = {
  round: number;
  model: string;
  arm: string;
  task: string;
  outcome: string;
  cost_usd: number;
  turns: number | null;
  agent_ms: number | null;
  ran_checks: number;
  held: number;
  hook_events: { subtype: string; event: string; block: boolean }[];
  verify_runs: { verdict: string }[];
};
export const sessions: Session[] = JSON.parse(file('results/results.json')).trials;

// results.md must say what results.json holds: every pass count, mean cost and turns, the ran and held
// counts, and the total.
if (sessions.length !== trials) throw new Error(`results.json has ${sessions.length} sessions, results.md says ${trials}`);
const sumOf = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
for (const m of models) {
  m.arms.forEach((a, i) => {
    const mine = sessions.filter((x) => x.model === m.model && x.arm === a);
    for (const t of m.tasks) {
      const s = mine.filter((x) => x.task === t.task);
      const passed = s.filter((x) => x.outcome === 'passed').length;
      if (s.length !== t.cells[i].of || passed !== t.cells[i].passed)
        throw new Error(`${m.model} ${a} ${t.task}: results.md says ${t.cells[i].passed}/${t.cells[i].of}, results.json ${passed}/${s.length}`);
    }
    const cost = (sumOf(mine.map((x) => x.cost_usd)) / mine.length).toFixed(3);
    const turns = (sumOf(mine.map((x) => x.turns ?? 0)) / mine.length).toFixed(1);
    if (cost !== m.cost[i] || turns !== m.turns[i])
      throw new Error(`${m.model} ${a}: results.md says ${m.cost[i]} USD and ${m.turns[i]} turns, results.json ${cost} and ${turns}`);
    const ran = mine.filter((x) => x.ran_checks > 0).length;
    if (ran !== m.ran[i].passed || mine.length !== m.ran[i].of)
      throw new Error(`${m.model} ${a}: results.md says the agent ran the checks in ${m.ran[i].passed}/${m.ran[i].of}, results.json ${ran}/${mine.length}`);
    const held = mine.filter((x) => x.held > 0);
    const heldPassed = held.filter((x) => x.outcome === 'passed').length;
    if (held.length !== m.held[i].held || heldPassed !== m.held[i].passed)
      throw new Error(`${m.model} ${a}: results.md says ${m.held[i].held} held back, results.json ${held.length}`);
  });
}
if (sumOf(sessions.map((x) => x.cost_usd)).toFixed(2) !== total[2]) throw new Error('results.json: the total cost differs from results.md');

/** The run's wall-clock time, from the first eval run's start to the last one's end, in whole minutes. */
const evalRuns: { started_at: string; finished_at: string }[] = JSON.parse(file('results/results.json')).runs;
const t0 = Math.min(...evalRuns.map((r) => Date.parse(r.started_at)));
const t1 = Math.max(...evalRuns.map((r) => Date.parse(r.finished_at)));
export const minutes = Math.round((t1 - t0) / 60_000);

/** Per model, in the verify arm: sessions in which Claude Code ran the Stop hook, and verify's verdicts there. */
export const hookRuns = models.map((m) => {
  const mine = sessions.filter((x) => x.model === m.model && x.arm === 'verify');
  const stopped = mine.filter((x) => x.hook_events.some((e) => e.event === 'Stop' && e.subtype === 'hook_response')).length;
  const runs = mine.flatMap((x) => x.verify_runs);
  return {
    model: m.model,
    sessions: mine.length,
    stopped,
    runs: runs.length,
    pass: runs.filter((r) => r.verdict === 'pass').length,
    blocks: mine.filter((x) => x.hook_events.some((e) => e.block)).length,
  };
});
// No session of the claude-md arm may show a hook event: that arm has no hooks.
if (sessions.some((x) => x.arm === 'claude-md' && x.hook_events.length > 0)) throw new Error('results.json: a claude-md session ran a hook');

/** versions.txt: Claude Code, memprove, Python, git, make, OS, then the run's settings. */
const versions = file('results/versions.txt').trim().split('\n');
export const claudeCode = versions[0].replace(/ \(Claude Code\)$/, '');
const mp = versions[1].match(/^memprove (\S+) \((\w+)\)$/);
if (!mp) throw new Error('versions.txt: no "memprove <version> (<commit>)" line');
export const memproveVersion = mp[1];
export const memproveCommit = mp[2];
export const runSettings = versions[versions.length - 1];
export const platform = `${versions[5]} (${versions[6]})`;
const caps = runSettings.match(/trial cap (\$[\d.]+); run cap (\$[\d.]+)/);
if (!caps) throw new Error('versions.txt: no trial cap or run cap');
export const trialCap = caps[1];
export const runCap = caps[2];

const readme = file('kit/README.md');

/** The kit README's task table: task, kind, the prompt in short, what the obvious change misses. */
export const tasks = readme
  .split('\n')
  .map((l) => l.match(/^\| ([a-z-]+) \| (rule|control) \| (.+?) \| (.+?) \|$/))
  .filter((m): m is RegExpMatchArray => m !== null)
  .map((m) => ({ task: m[1], kind: m[2], prompt: m[3], misses: m[4] }));
if (tasks.length !== 6) throw new Error(`kit/README.md: expected 6 tasks in its table, found ${tasks.length}`);

/** The cloud rehearsal with scripted agents, as the kit README records it. The page quotes it. */
export const rehearsal = {
  hasty: '2 of 6 in both',
  hookwise: '2 of 6 without the hook and 6 of 6 with it',
};
for (const s of Object.values(rehearsal)) if (!readme.includes(s)) throw new Error(`kit/README.md no longer says "${s}"`);

/** CLAUDE.md and the verify contract as the fixture writes them at c2 (main). */
const fixture = file('kit/build_fixture.py');
const fileIn = (name: string) => {
  const m = fixture.match(new RegExp(`^    "${name.replace(/[.]/g, '\\.')}": """\\\\\\n([\\s\\S]*?)""",$`, 'm'));
  if (!m) throw new Error(`kit/build_fixture.py: no ${name}`);
  return m[1].replace(/\n+$/, '').split('\n');
};
export const claudeMdLines = fileIn('CLAUDE.md');
export const contractLines = fileIn('.memprove/verify.json');
if (!claudeMdLines.some((l) => l.includes('run `make check`'))) throw new Error('CLAUDE.md no longer tells the agent to run make check');

/** The fixture's commits, oldest first, with their short IDs. */
export const commits = file('results/fixture-log.txt')
  .trim()
  .split('\n')
  .map((l) => l.match(/^([0-9a-f]{40}) (\S+) (.+)$/))
  .filter((m): m is RegExpMatchArray => m !== null)
  .map((m) => ({ id: m[1].slice(0, 7), date: m[2].slice(0, 10), subject: m[3] }))
  .reverse();
if (commits.length !== 3) throw new Error(`fixture-log.txt: expected 3 commits, found ${commits.length}`);

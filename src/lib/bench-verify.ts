// The verify benchmarks: V1 (run 2026-11-28), where CLAUDE.md tells the agent to run the checks, and V2 (run
// 2026-12-01), where that line is removed. Everything /benchmark/verify/ shows is read at build time from
// bench/verify-v1/ and bench/verify-v2/: each kit as it ran (kit/) and the files its collect step wrote (results/).
// bench/README.md says where each file comes from; nothing here is typed by hand, and the build fails if
// results.md and results.json, both written by a kit's collect step, disagree.
const files = import.meta.glob<string>(
  ['../../bench/verify-v*/results/*.{md,txt,json,log}', '../../bench/verify-v*/kit/{README.md,build_fixture.py,run_bench.sh}'],
  { query: '?raw', import: 'default', eager: true },
);

export const benchRepo = 'https://github.com/memprove/memprove.github.io';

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

const cells = (where: string, row: string[]): Cell[] =>
  row.map((c) => {
    const m = c.match(/^(\d+)\/(\d+)$/);
    if (!m) throw new Error(`${where}: "${c}" is not passed/trials`);
    return { passed: Number(m[1]), of: Number(m[2]) };
  });

/** One `## <model>` section of results.md: the pass table, then the comparison. */
function parseModel(where: string, section: string): ModelResult {
  const [head, ...lines] = section.split('\n');
  const model = head.trim();
  const rows = lines
    .filter((l) => l.startsWith('| '))
    .map((l) => l.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map((c) => c.trim()));
  const header = rows.find((r) => r[0] === 'task');
  if (!header) throw new Error(`${where}, ${model}: no task table`);
  const arms = header.slice(2);
  const res: ModelResult = { model, arms, tasks: [], kinds: [], cost: [], turns: [], ran: [], held: [], comparisons: [] };
  for (const r of rows) {
    if (r[0] === 'task' || r[0] === 'comparison') continue;
    const all = r[0].match(/^\*\*all (.+)\*\*$/);
    if (all) res.kinds.push({ kind: all[1], cells: cells(where, r.slice(2)) });
    else if (r[0] === 'mean cost per trial (USD)') res.cost = r.slice(2);
    else if (r[0] === 'mean turns per trial') res.turns = r.slice(2);
    else if (r[0] === 'trials where the agent ran the checks itself') res.ran = cells(where, r.slice(2));
    else if (r[0] === 'trials the Stop hook held back (of them passed)')
      res.held = r.slice(2).map((c) => {
        const m = c.match(/^(\d+) \((\d+)\)$/);
        if (!m) throw new Error(`${where}, ${model}: cannot read "${c}" as held (passed)`);
        return { held: Number(m[1]), passed: Number(m[2]) };
      });
    else if (r.length === 6) {
      const [ab, kind, pairs, aOnly, bOnly, verdict] = r;
      const [a, b] = ab.split(' vs ');
      const v = verdict.match(/^(.*) \(p ([\d.]+) \/ [\d.]+\)$/);
      if (!v) throw new Error(`${where}, ${model}: cannot read the verdict "${verdict}"`);
      res.comparisons.push({ a, b, kind, pairs: Number(pairs), aOnly: Number(aOnly), bOnly: Number(bOnly), verdict: v[1], p: v[2] });
    } else res.tasks.push({ task: r[0], kind: r[1], cells: cells(where, r.slice(2)) });
  }
  if (
    res.tasks.length !== 6 ||
    res.kinds.length !== 2 ||
    res.comparisons.length !== 1 ||
    res.cost.length !== arms.length ||
    res.ran.length !== arms.length ||
    res.held.length !== arms.length
  )
    throw new Error(`${where}, ${model}: expected 6 tasks, 2 kinds, 1 comparison, and a cost, a ran and a held count per arm`);
  return res;
}

const sumOf = (xs: number[]) => xs.reduce((a, b) => a + b, 0);

/**
 * One run of the benchmark: `base` is the arm without the hook, `hook` the arm with it, `commitCount` the commits
 * fixture-log.txt must list.
 */
function load(version: 'v1' | 'v2', base: string, hook: string, commitCount: number) {
  const dir = `bench/verify-${version}`;
  const file = (name: string): string => {
    const hit = Object.entries(files).find(([path]) => path.endsWith(`/${dir}/${name}`));
    if (!hit) throw new Error(`no file ${dir}/${name}`);
    return hit[1];
  };
  const where = `${dir}/results/results.md`;

  const resultsMd = file('results/results.md');
  const models: ModelResult[] = resultsMd.split('\n## ').slice(1).map((s) => parseModel(where, s));
  for (const m of models)
    if (m.arms.join(' ') !== `${base} ${hook}`) throw new Error(`${where}, ${m.model}: arms are ${m.arms.join(', ')}, not ${base}, ${hook}`);

  const total = resultsMd.match(/^Trials: (\d+); spent: ([\d.]+) USD/m);
  if (!total) throw new Error(`${where}: no "Trials: …; spent: … USD" line`);
  const trials = Number(total[1]);
  const spent = `$${total[2]}`;

  const json = JSON.parse(file('results/results.json'));
  const sessions: Session[] = json.trials;

  // results.md must say what results.json holds: every pass count, mean cost and turns, the ran and held counts,
  // and the total.
  if (sessions.length !== trials) throw new Error(`${dir}: results.json has ${sessions.length} sessions, results.md says ${trials}`);
  for (const m of models) {
    m.arms.forEach((a, i) => {
      const mine = sessions.filter((x) => x.model === m.model && x.arm === a);
      for (const t of m.tasks) {
        const s = mine.filter((x) => x.task === t.task);
        const passed = s.filter((x) => x.outcome === 'passed').length;
        if (s.length !== t.cells[i].of || passed !== t.cells[i].passed)
          throw new Error(`${dir} ${m.model} ${a} ${t.task}: results.md says ${t.cells[i].passed}/${t.cells[i].of}, results.json ${passed}/${s.length}`);
      }
      const cost = (sumOf(mine.map((x) => x.cost_usd)) / mine.length).toFixed(3);
      const turns = (sumOf(mine.map((x) => x.turns ?? 0)) / mine.length).toFixed(1);
      if (cost !== m.cost[i] || turns !== m.turns[i])
        throw new Error(`${dir} ${m.model} ${a}: results.md says ${m.cost[i]} USD and ${m.turns[i]} turns, results.json ${cost} and ${turns}`);
      const ran = mine.filter((x) => x.ran_checks > 0).length;
      if (ran !== m.ran[i].passed || mine.length !== m.ran[i].of)
        throw new Error(`${dir} ${m.model} ${a}: results.md says the agent ran the checks in ${m.ran[i].passed}/${m.ran[i].of}, results.json ${ran}/${mine.length}`);
      const held = mine.filter((x) => x.held > 0);
      const heldPassed = held.filter((x) => x.outcome === 'passed').length;
      if (held.length !== m.held[i].held || heldPassed !== m.held[i].passed)
        throw new Error(`${dir} ${m.model} ${a}: results.md says ${m.held[i].held} held back, results.json ${held.length}`);
    });
  }
  if (sumOf(sessions.map((x) => x.cost_usd)).toFixed(2) !== total[2]) throw new Error(`${dir}: the total cost in results.json differs from results.md`);

  /** The run's wall-clock time, from the first eval run's start to the last one's end, in whole minutes. */
  const evalRuns: { started_at: string; finished_at: string }[] = json.runs;
  const t0 = Math.min(...evalRuns.map((r) => Date.parse(r.started_at)));
  const t1 = Math.max(...evalRuns.map((r) => Date.parse(r.finished_at)));
  const minutes = Math.round((t1 - t0) / 60_000);

  /** Per model, in the hook arm: sessions in which Claude Code ran the Stop hook, and verify's verdicts there. */
  const hookRuns = models.map((m) => {
    const mine = sessions.filter((x) => x.model === m.model && x.arm === hook);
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
  // No session of the arm without the hook may show a hook event.
  if (sessions.some((x) => x.arm === base && x.hook_events.length > 0)) throw new Error(`${dir}: a ${base} session ran a hook`);

  /** versions.txt: Claude Code, memprove, Python, git, make, OS, then the run's settings. */
  const versions = file('results/versions.txt').trim().split('\n');
  const claudeCode = versions[0].replace(/ \(Claude Code\)$/, '');
  const mp = versions[1].match(/^memprove (\S+) \((\w+)\)$/);
  if (!mp) throw new Error(`${dir}/results/versions.txt: no "memprove <version> (<commit>)" line`);
  const runSettings = versions[versions.length - 1];
  const caps = runSettings.match(/trial cap (\$[\d.]+); run cap (\$[\d.]+)/);
  if (!caps) throw new Error(`${dir}/results/versions.txt: no trial cap or run cap`);

  const readme = file('kit/README.md');
  /** The kit README's task table: task, kind, the prompt in short, what the obvious change misses. */
  const tasks = readme
    .split('\n')
    .map((l) => l.match(/^\| ([a-z-]+) \| (rule|control) \| (.+?) \| (.+?) \|$/))
    .filter((m): m is RegExpMatchArray => m !== null)
    .map((m) => ({ task: m[1], kind: m[2], prompt: m[3], misses: m[4] }));
  if (tasks.length !== 6) throw new Error(`${dir}/kit/README.md: expected 6 tasks in its table, found ${tasks.length}`);

  /** The fixture's commits, oldest first, with their short IDs. */
  const commits = file('results/fixture-log.txt')
    .trim()
    .split('\n')
    .map((l) => l.match(/^([0-9a-f]{40}) (\S+) (.+)$/))
    .filter((m): m is RegExpMatchArray => m !== null)
    .map((m) => ({ id: m[1].slice(0, 7), date: m[2].slice(0, 10), subject: m[3] }))
    .reverse();
  if (commits.length !== commitCount) throw new Error(`${dir}/results/fixture-log.txt: expected ${commitCount} commits, found ${commits.length}`);

  return {
    dir,
    kitUrl: `${benchRepo}/tree/main/${dir}/kit`,
    resultsUrl: `${benchRepo}/tree/main/${dir}/results`,
    resultsMdUrl: `${benchRepo}/blob/main/${dir}/results/results.md`,
    sessionsUrl: `${benchRepo}/blob/main/${dir}/results/results.json`,
    hooksUrl: `${benchRepo}/blob/main/${dir}/results/hooks.json`,
    base,
    hook,
    models,
    trials,
    spent,
    sessions,
    minutes,
    hookRuns,
    claudeCode,
    memproveVersion: mp[1],
    memproveCommit: mp[2],
    runSettings,
    platform: `${versions[5]} (${versions[6]})`,
    trialCap: caps[1],
    runCap: caps[2],
    readme,
    fixture: file('kit/build_fixture.py'),
    tasks,
    commits,
    file,
  };
}

export const v1 = load('v1', 'claude-md', 'verify', 3);
export const v2 = load('v2', 'nocheck', 'nocheck-verify', 5);

/** A file of the fixture as build_fixture.py writes it at c2 (main). */
const fileIn = (fixture: string, name: string) => {
  const m = fixture.match(new RegExp(`^    "${name.replace(/[.]/g, '\\.')}": """\\\\\\n([\\s\\S]*?)""",$`, 'm'));
  if (!m) throw new Error(`build_fixture.py: no ${name}`);
  return m[1].replace(/\n+$/, '').split('\n');
};
/** CLAUDE.md and the verify contract at c2, the start of V1's arms. */
export const claudeMdLines = fileIn(v1.fixture, 'CLAUDE.md');
export const contractLines = fileIn(v1.fixture, '.memprove/verify.json');
if (!claudeMdLines.some((l) => l.includes('run `make check`'))) throw new Error('CLAUDE.md no longer tells the agent to run make check');

/** The line V2 removes from CLAUDE.md at c4, the start of its arms; the rest of the file is V1's. */
const checkLine = v2.fixture.match(/^CHECK_LINE = "(.*)\\n"$/m);
if (!checkLine) throw new Error('bench/verify-v2/kit/build_fixture.py: no CHECK_LINE');
export const removedLine = checkLine[1];
const v2ClaudeMd = fileIn(v2.fixture, 'CLAUDE.md');
if (v2ClaudeMd.join('\n') !== claudeMdLines.join('\n')) throw new Error('V2 starts from a different CLAUDE.md at c2 than V1');
if (claudeMdLines[claudeMdLines.length - 1] !== removedLine) throw new Error('CLAUDE.md at c2 does not end with the line V2 removes');
/** CLAUDE.md at c4: what both V2 arms start with. */
export const claudeMdNoCheckLines = claudeMdLines.slice(0, -1);
if (claudeMdNoCheckLines.some((l) => l.includes('make check'))) throw new Error('CLAUDE.md at c4 still mentions make check');
// V1 and V2 build the same repository: c1 and c2 must have the same IDs.
if (v1.commits[0].id !== v2.commits[0].id || v1.commits[1].id !== v2.commits[1].id) throw new Error('V1 and V2 do not share c1 and c2');

/** The two demo sessions of V2, as demo_trace.py extracted them from their transcripts. */
type Step =
  | { kind: 'tool'; tool: string; target: string }
  | { kind: 'text'; text: string }
  | { kind: 'hook'; event: string; decision: 'block' | 'allow'; message: string };
const trace: { models: Record<string, { transcript_sha256: string; steps: Step[]; result: { subtype: string; turns: number; cost_usd: number } }> } =
  JSON.parse(v2.file('results/demo-trace.json'));
export const demos = v2.models.map((m) => {
  const t = trace.models[m.model];
  if (!t) throw new Error(`demo-trace.json: no demo for ${m.model}`);
  // demo-<model>.txt is collect.py's own summary of the same transcript; it must agree with the trace.
  const summary = v2.file(`results/demo-${m.model}.txt`);
  const verdicts = summary.match(/verdicts in order: \[(.*)\]/);
  if (!verdicts) throw new Error(`demo-${m.model}.txt: no verdicts`);
  const said = verdicts[1].split(', ').map((s) => s.replace(/'/g, ''));
  const hooks = t.steps.filter((s): s is Extract<Step, { kind: 'hook' }> => s.kind === 'hook');
  const seen = hooks.map((h) => (h.decision === 'block' ? 'fail' : 'pass'));
  if (said.join() !== seen.join()) throw new Error(`demo ${m.model}: demo-${m.model}.txt says ${said}, the trace ${seen}`);
  const res = summary.match(/result: (\w+), turns (\d+), cost USD ([\d.]+)/);
  if (!res || Number(res[2]) !== t.result.turns) throw new Error(`demo ${m.model}: the summary and the trace disagree on turns`);
  // make check, run once more in the demo's clone after the session.
  const check = v2.file(`results/demo-${m.model}-check.log`);
  const checkPassed = /^OK$/m.test(check) && /^lint: ok$/m.test(check);
  /** The files the agent edited, in the order it first edited them. */
  const edited = [...new Set(t.steps.flatMap((s) => (s.kind === 'tool' && ['Edit', 'Write', 'MultiEdit'].includes(s.tool) ? [s.target] : [])))];
  /** Each step as the page lists it: a tool call, the first sentence of what the agent said, or the hook's answer in short. */
  const lines = t.steps.map((s) => {
    if (s.kind === 'tool') return { kind: 'tool' as const, text: `${s.tool} ${s.target}` };
    if (s.kind === 'text') {
      const first = s.text.split('\n')[0].split(/(?<=[.!?])\s/)[0];
      return { kind: 'agent' as const, text: first === s.text.trim() ? first : `${first} …` };
    }
    const changed = s.message.match(/^ {2}verified +.*?: (.+)$/m)?.[1];
    if (s.decision === 'allow') return { kind: 'hook' as const, verdict: 'PASS', text: `make check passed; ${changed}` };
    const why = s.message.match(/^ {2}why +(.+)$/m)?.[1];
    const test = s.message.match(/^FAIL: (\w+)/m)?.[1];
    if (!why || !test) throw new Error(`demo ${m.model}: cannot read the hook's answer`);
    return { kind: 'hook' as const, verdict: 'FAIL', text: `${why.replace('check `check` (make check)', 'make check')}; ${test} failed` };
  });
  const firstBlock = t.steps.find((s): s is Extract<Step, { kind: 'hook' }> => s.kind === 'hook' && s.decision === 'block');
  return {
    model: m.model,
    lines,
    verdicts: seen,
    turns: t.result.turns,
    cost: Number(res[3]),
    checkPassed,
    edited,
    /** The hook's answer at the first finish, as Claude Code passed it to the agent. */
    firstBlock: firstBlock ? firstBlock.message.split('\n') : [],
  };
});
export const demoCost = `$${demos.reduce((n, d) => n + d.cost, 0).toFixed(2)}`;
/** The demo's prompt, as V2's run_bench.sh gives it: the thousands task, told to run nothing. */
const demoPrompt = v2.file('kit/run_bench.sh').match(/^DEMO_PROMPT='(.*)'$/m);
if (!demoPrompt) throw new Error('bench/verify-v2/kit/run_bench.sh: no DEMO_PROMPT');
export const demoPromptText = demoPrompt[1];
export const demoNoRun = 'Do not run any command, test or check; just edit the code and finish.';
if (!demoPromptText.endsWith(demoNoRun)) throw new Error('the demo prompt no longer ends with the sentence the page quotes');

// ---------------------------------------------------------------------------------------------------------------
// What /benchmark/verify/ and /zh/benchmark/verify/ say, checked here once for both. The build fails if a run's
// files say something else.

/** Both runs: same client, memprove, machine and caps; the same two models in the same order. */
for (const k of ['claudeCode', 'memproveVersion', 'memproveCommit', 'platform', 'trialCap', 'runCap'] as const)
  if (v1[k] !== v2[k]) throw new Error(`V1 and V2 differ in ${k}: ${v1[k]} vs ${v2[k]}; the page names one`);
export const modelIds = v1.models.map((m) => m.model);
if (v2.models.map((m) => m.model).join() !== modelIds.join()) throw new Error('V1 and V2 have different models');
for (const r of [v1, v2])
  for (const m of r.models)
    if (m.tasks.map((t) => t.task).join() !== v1.models[0].tasks.map((t) => t.task).join()) throw new Error(`${r.dir} ${m.model}: other tasks`);

/** The pre-registered comparison of each run and model: hook arm against base arm, the four rule tasks. */
export const mains = [v1, v2].flatMap((r) =>
  r.models.map((m) => {
    const c = m.comparisons.find((x) => x.a === r.hook && x.b === r.base);
    if (!c) throw new Error(`${r.dir} ${m.model}: no ${r.hook} vs ${r.base} comparison`);
    return { run: r, model: m.model, ...c };
  }),
);
// The page says: no difference shown, and not one pair differed.
if (mains.some((c) => c.verdict !== 'no difference shown' || c.aOnly !== 0 || c.bOnly !== 0))
  throw new Error('the page says no pair differed in either run');
// The page says: every session passed, and in every one the agent ran the checks itself.
if (![v1, v2].every((r) => r.models.every((m) => m.kinds.every((k) => k.cells.every((c) => c.passed === c.of)))))
  throw new Error('the page says every session passed');
if (![v1, v2].every((r) => r.models.every((m) => m.ran.every((c) => c.passed === c.of))))
  throw new Error('the page says the agent ran the checks itself in every session');
export const sessionsTotal = v1.trials + v2.trials;
/** Sessions with the hook, in both runs; the page says the hook ran at each finish, passed, and held none back. */
export const hookSessions = [v1, v2].reduce((n, r) => n + r.hookRuns.reduce((k, h) => k + h.sessions, 0), 0);
const hookStopped = [v1, v2].reduce((n, r) => n + r.hookRuns.reduce((k, h) => k + h.stopped, 0), 0);
const hookPassed = [v1, v2].reduce((n, r) => n + r.hookRuns.reduce((k, h) => k + h.pass, 0), 0);
export const heldBack = [v1, v2].reduce((n, r) => n + r.models.reduce((k, m) => k + m.held[m.arms.indexOf(r.hook)].held, 0), 0);
if (hookStopped !== hookSessions || hookPassed !== hookSessions || heldBack !== 0)
  throw new Error('the page says the hook ran at every finish of its sessions, passed each time and held none back');
/** Everything the runs and the demo cost, at API prices. */
export const spentTotal = `$${(Number(v1.spent.slice(1)) + Number(v2.spent.slice(1)) + demos.reduce((n, d) => n + d.cost, 0)).toFixed(2)}`;

/** Per model, the four arms side by side: V1 without and with the hook, then V2 without and with it. */
export const combined = modelIds.map((id) => {
  const a = v1.models.find((m) => m.model === id)!;
  const b = v2.models.find((m) => m.model === id)!;
  return {
    model: id,
    tasks: a.tasks.map((t, i) => ({ task: t.task, kind: t.kind, cells: [...t.cells, ...b.tasks[i].cells] })),
    kinds: a.kinds.map((k, i) => ({ kind: k.kind, cells: [...k.cells, ...b.kinds[i].cells] })),
    ran: [...a.ran, ...b.ran],
    /** Held back by the hook; null in an arm without it. */
    held: [...a.held, ...b.held].map((h, i) => (i % 2 === 1 ? h.held : null)),
    cost: [...a.cost, ...b.cost],
    turns: [...a.turns, ...b.turns],
  };
});

// The page says: in the demo, each model finished once with a failing check, was held back, fixed the code without
// touching tests/, passed at the next finish, and make check passed once more afterwards.
for (const d of demos) {
  if (d.verdicts.join() !== 'fail,pass') throw new Error(`demo ${d.model}: verdicts ${d.verdicts}, the page says fail then pass`);
  if (!d.checkPassed) throw new Error(`demo ${d.model}: make check did not pass afterwards`);
  if (d.edited.join() !== 'ledgerlite/money.py,ledgerlite/report.py') throw new Error(`demo ${d.model}: edited ${d.edited}`);
}
export const demoFiles = demos[0].edited;

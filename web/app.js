"use strict";

const $ = (id) => document.getElementById(id);
const colors = ["#9db9ff", "#e7acfc", "#ffc482", "#8de2d3", "#ef9eaf", "#c6db96", "#f1d56f", "#8cd8ff"];
const verdicts = { pass: "通過", fail: "不通過", limit: "出力上限", pending: "未表示／記録なし" };
const symbols = { pass: "✓", fail: "×", limit: "!", pending: "—" };
const finalVerdicts = new Set(["pass", "fail", "limit"]);
const maxModels = 7;
const replayDurationMs = 40000;
const truthDigest = "56a51aeed719710b329fe33ea38bea24123b96c787acb05517b3041f27077aa3";
const resultFields = ["verdict", "tokens", "seconds", "ttft", "firstText", "effectivePP", "effectiveTG", "enginePP", "engineTG"];
const profileFields = {
  os: "推論サーバーのOS", quantization: "量子化", engine: "推論エンジン", gpu: "GPU", cpu: "CPU", ram: "RAM",
  thinking: "思考モード", thinking_budget: "思考予算", context_tokens: "コンテキスト",
  kv_cache: "KVキャッシュ", drafting: "投機・ドラフター", top_k: "top_k（サーバー）",
  server_parallel: "サーバー並列枠", cache: "キャッシュ", extra: "追加条件",
  grader: "採点ランタイム",
};
const format = new Intl.NumberFormat("ja-JP", { maximumFractionDigits: 1 });
const efficiencyFormat = new Intl.NumberFormat("ja-JP", { maximumFractionDigits: 3 });
let datasets = [];
let selected;
let active = new Set();
let visible = [];
let lanes = [];
let current;
let elapsed = 0;
let duration = 0;
let measured = false;
let frame = null;
let previousFrame = 0;
let shownCounts = "";
let rankMode = "passed";

function node(tag, className, content) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (content !== undefined) element.textContent = content;
  return element;
}

function runColor(element, index) {
  element.style.setProperty("--run-color", colors[index % colors.length]);
  return element;
}

function osBadge(run) {
  const platform = run.profile?.os;
  const [label, style] = platform === "Windows" ? ["Win", "win"]
    : platform === "Linux" ? ["Linux", "linux"]
    : platform === "macOS" ? ["macOS", "mac"] : ["未記録", "unknown"];
  const badge = node("span", `os-badge os-${style}`, label);
  badge.title = `推論サーバーのOS: ${platform ?? "未記録"}`;
  return badge;
}

function setOptions(select, rows, value) {
  select.replaceChildren(...rows.map(([key, text]) => new Option(text, key)));
  select.value = value;
}

function shownRuns() {
  return selected.runs.map((run, i) => ({ ...run, i })).filter(({ i }) => active.has(i));
}

function updatePicker() {
  $("selection-label").textContent = `表示する構成 ${active.size} / ${maxModels}`;
  for (const check of $("runs").querySelectorAll("input")) check.disabled = !check.checked && active.size >= maxModels;
}

function stop() {
  cancelAnimationFrame(frame);
  frame = null;
  $("play").textContent = "▶ 再生";
}

function chooseDataset(id) {
  stop();
  const dataset = datasets.find((entry) => entry.id === id);
  const runs = dataset.runs.filter((run) =>
    dataset.questions.every((question) => finalVerdicts.has(run.results[question.id]?.verdict)));
  selected = { ...dataset, runs };
  const stored = localStorage.getItem("tsugunami-llm-bench-models:" + id);
  const names = stored ? new Set(JSON.parse(stored)) : null;
  const matching = runs.flatMap((run, i) => names?.has(run.name) ? [i] : []);
  active = new Set(matching.length ? matching.slice(0, maxModels) : runs.slice(0, maxModels).map((_, i) => i));
  setOptions($("dataset"), datasets.map((dataset) => [dataset.id, dataset.title]), id);
  $("dataset").disabled = false;
  const categories = [...new Set(selected.questions.map((question) => question.category))];
  setOptions($("category"), [["", "すべて"], ...categories.map((category) => [category, category])], "");
  $("disagreement").checked = false;
  $("metric-method").value = "effective";
  $("runs").replaceChildren(...runs.map((run, i) => {
    const label = node("label", "check");
    const check = node("input");
    check.type = "checkbox";
    check.checked = active.has(i);
    check.addEventListener("change", () => {
      if (!check.checked && active.size === 1) {
        check.checked = true;
        return;
      }
      if (check.checked) active.add(i);
      else active.delete(i);
      localStorage.setItem("tsugunami-llm-bench-models:" + id, JSON.stringify(shownRuns().map((run) => run.name)));
      updatePicker();
      filter();
    });
    label.append(check, runColor(node("i", "run-color"), i), node("span", null, run.name));
    return label;
  }));
  $("model-picker").open = false;
  $("model-picker").hidden = !runs.length;
  updatePicker();
  current = null;
  $("board").hidden = false;
  filter();
}

function filter() {
  stop();
  const category = $("category").value;
  const differences = $("disagreement").checked;
  const runs = shownRuns();
  visible = runs.length ? selected.questions.filter((question) => {
    if (category && category !== question.category) return false;
    if (!differences) return true;
    const statuses = runs.map((run) => run.results[question.id]?.verdict).filter(Boolean);
    return new Set(statuses).size > 1;
  }) : [];
  lanes = runs.map((run) => {
    const hasTimes = selected.questions.every(({ id }) => {
      const seconds = run.results[id].seconds;
      return Number.isFinite(seconds) && seconds >= 0;
    });
    // Preserve each completion's position on the original clock, even when hiding questions.
    let cumulative = 0;
    const originalTimes = hasTimes ? new Map(selected.questions.map(({ id }) =>
      [id, cumulative += run.results[id].seconds])) : null;
    const finishTime = originalTimes?.get(visible.at(-1)?.id);
    return { ...run, originalTimes, finishTime, cells: [], revealed: 0, highlight: -1 };
  });
  measured = lanes.length > 0 && lanes.every((run) => run.originalTimes);
  for (const run of lanes) run.times = visible.map(({ id }, i) => measured ? run.originalTimes.get(id) : i + 1);
  duration = Math.max(0, ...lanes.map((run) => run.times.at(-1) ?? 0));
  elapsed = duration;
  if (!visible.some(({ id }) => id === current)) current = null;
  buildMatrix(lanes);
  paint();
}

function completedAt(times, time) {
  let lower = 0;
  let upper = times.length;
  while (lower < upper) {
    const middle = Math.floor((lower + upper) / 2);
    if (times[middle] <= time) lower = middle + 1;
    else upper = middle;
  }
  return lower;
}

function medianDetail(results, key) {
  const values = results.map((r) => r[key]).filter(Number.isFinite).sort((a, b) => a - b);
  const size = values.length;
  const midpoint = Math.floor(size / 2);
  const value = size ? (values[midpoint] + values[Math.floor((size - 1) / 2)]) / 2 : null;
  return [value, size];
}

function rateFields() {
  const prefix = $("metric-method").value;
  return [
    ["TG", prefix + "TG", "tok/s", 1],
    ["プリフィル", prefix + "PP", "tok/s", 1],
    ["TTFT", "ttft", "ms", 1000],
  ];
}

function modelLabel(run, settings = false) {
  const header = runColor(node("th", "model-name"), run.i);
  header.scope = "row";
  header.title = run.name;
  if (settings) {
    const label = node("button", "model-caption model-settings", run.name);
    label.type = "button";
    label.setAttribute("aria-haspopup", "dialog");
    label.title = `${run.name}の計測設定`;
    label.addEventListener("click", () => showSettings(run));
    const { quantization, thinking, thinking_budget: budget } = run.profile || {};
    const budgetLabel = Number.isFinite(budget) ? format.format(budget) : budget;
    const thinkingLabel = thinking ? `思考 ${thinking}${budgetLabel && budgetLabel !== "適用なし" ? " " + budgetLabel : ""}` : "思考 未記録";
    const subtitle = [quantization || "量子化 未記録", thinkingLabel].join(" · ");
    const metadata = node("span", "model-profile", subtitle);
    metadata.title = subtitle;
    const heading = node("div", "model-heading");
    heading.append(osBadge(run), label);
    header.append(heading, metadata);
  } else header.append(node("span", "model-caption", run.name));
  return header;
}

function showSettings(run) {
  $("settings-title").textContent = run.name;
  const fields = [
    ["モデルID", run.config?.model || run.detail],
    ...Object.entries(profileFields).map(([key, label]) => [label, run.profile?.[key]]),
    ...Object.entries(run.config?.options || {}),
  ];
  $("settings-fields").replaceChildren(...fields.flatMap(([label, value]) => {
    const text = typeof value === "number" ? format.format(value) : value === undefined || value === null ? "未記録" : String(value);
    return [node("dt", null, label), node("dd", null, text)];
  }));
  $("run-settings").showModal();
}

function scoreStats(counts) {
  const fields = rateFields();
  const codeCategory = $("category").value === "コード";
  const splitScore = selected.scoring === "json-and-code";
  const jsonOnly = splitScore && !codeCategory;
  $("score-label").textContent = jsonOnly ? "厳密JSON" : splitScore ? "Python構文" : "通過率";
  const index = current ? visible.findIndex(({ id }) => id === current) : -1;
  return lanes.map((run, i) => {
    const count = counts[i];
    const revealed = visible.slice(0, count);
    const results = revealed.map(({ id }) => run.results[id]);
    const reported = results.map((result) => result.tokens).filter(Number.isFinite);
    const scored = jsonOnly ? revealed.filter((q) => q.category !== "コード").map(({ id }) => run.results[id]) : results;
    const passed = scored.filter(({ verdict }) => verdict === "pass");
    const scoredTokens = scored.every((result) => Number.isFinite(result.tokens))
      ? scored.reduce((sum, result) => sum + result.tokens, 0) : 0;
    const metrics = fields.map(([label, key, unit, multiplier]) => {
      const [median, samples] = medianDetail(results, key);
      return { label, unit, samples, value: median === null ? null : median * multiplier };
    });
    const highlight = index >= 0 ? index : count - 1;
    return {
      run, metrics, count, reported: reported.length, tokens: reported.reduce((sum, n) => sum + n, 0),
      passed: passed.length, scored: scored.length, efficiency: scoredTokens > 0 ? 1000 * passed.length / scoredTokens : null,
      highlight, result: highlight < count ? run.results[visible[highlight]?.id] : undefined,
    };
  });
}

function paintScores(stats) {
  const maxTokens = Math.max(1, ...stats.map((stat) => stat.tokens));
  $("scores").replaceChildren(...stats.map(({ run, metrics, count, tokens, reported, passed, scored, efficiency, result }) => {
    const row = runColor(node("tr", "score"), run.i);
    const total = node("td", "token-cell");
    const bar = node("div", "token-bar");
    bar.style.setProperty("--fill", `${100 * tokens / maxTokens}%`);
    bar.setAttribute("aria-hidden", "true");
    const tokenLine = node("div", "token-line");
    tokenLine.append(node("strong", null, reported ? format.format(tokens) : "—"));
    if (Number.isFinite(result?.tokens)) tokenLine.append(node("small", "question-tokens", "+" + format.format(result.tokens)));
    total.title = `出力トークンを取得できた設問 ${reported} / ${count} 件`;
    total.append(tokenLine, bar);
    const values = metrics.map(({ label, unit, value, samples }) => {
      const cell = node("td", "metric", value === null ? "—" : format.format(value));
      cell.dataset.label = label;
      if (value !== null) cell.title = `${label}中央値 ${cell.textContent} ${unit} · ${samples} 件`;
      return cell;
    });
    const status = result?.verdict ?? "pending";
    const verdict = node("td", "result-cell");
    const badge = node("span", `badge ${status}`);
    badge.title = verdicts[status];
    badge.append(node("span", "badge-icon", symbols[status]), node("span", "badge-label", status === "pending" ? "—" : verdicts[status]));
    verdict.append(badge, node("small", "run-progress", `${count} / ${visible.length}`));
    const efficiencyCell = node("td", "metric efficiency", efficiency === null ? "—" : efficiencyFormat.format(efficiency));
    efficiencyCell.dataset.label = "効率";
    efficiencyCell.title = "出力1,000トークンあたりの通過数";
    const rate = node("td", "accuracy");
    rate.append(
      node("strong", null, scored ? `${format.format(passed / scored * 100)}%` : "—"),
      node("small", null, `${passed} / ${scored}`),
    );
    const finish = node("td", "metric completion", count === visible.length && Number.isFinite(run.finishTime)
      ? clockText(run.finishTime) : "—");
    finish.dataset.label = "完了時間";
    row.append(modelLabel(run, true), total, ...values, efficiencyCell, verdict, finish, rate);
    return row;
  }));
  $("score-table").hidden = !stats.length;
  $("empty-runs").hidden = Boolean(stats.length);
}

function paintRanking(stats) {
  const bySpeed = rankMode === "speed";
  const eligible = stats.map(({ run, metrics: [tg], passed }) => ({
    run, value: bySpeed ? (tg.value === null ? null : Math.round(tg.value * 10) / 10) : passed,
  }));
  const ordered = eligible.sort((a, b) => (b.value ?? -1) - (a.value ?? -1));
  const scale = Math.max(1, bySpeed ? ordered[0]?.value ?? 0 : visible.length);
  const unit = bySpeed ? "tok/s" : "問";
  const list = $("rank-list");
  list.style.setProperty("--top-count", Math.max(1, Math.min(3, ordered.length)));
  $("rank-basis").textContent = bySpeed ? "TG中央値" : "累計通過数";
  let rank = 0;
  list.replaceChildren(...ordered.map(({ run, value }, i) => {
    if (value !== ordered[i - 1]?.value) rank = i + 1;
    const featured = i < 3;
    const item = runColor(node("li", featured ? "rank-item rank-feature" : "rank-item rank-line"), run.i);
    if (featured && value !== null) item.classList.add(`rank-place-${rank}`);
    const name = node("span", "rank-model");
    name.append(osBadge(run), node("span", "rank-name", run.name));
    const place = value === null ? "—" : `${rank}位`;
    const score = node("strong", "rank-count", value === null ? "—" : format.format(value));
    if (value !== null) score.append(node("small", "rank-unit", unit));
    item.title = `${place} · ${run.name} · ${score.textContent}`;
    item.append(node("span", "rank-number", place), name, score);
    if (featured) {
      const bar = node("div", "rank-bar");
      bar.style.setProperty("--fill", `${100 * (value ?? 0) / scale}%`);
      bar.setAttribute("aria-hidden", "true");
      item.append(bar);
    }
    return item;
  }));
}

function clockText(seconds) {
  const whole = Math.floor(seconds);
  const minutes = Math.floor(whole / 60);
  const tail = String(whole % 60).padStart(2, "0");
  return minutes < 60 ? `${minutes}:${tail}` : `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}:${tail}`;
}

function paint(force = true) {
  const question = current && visible.find((q) => q.id === current);
  $("case-meta").textContent = question ? `${question.category} · ${question.case}`
    : lanes.length ? (elapsed >= duration ? "最終結果" : "再生時点") : "";
  $("playback").hidden = $("matrix").hidden = $("ranking").hidden = !lanes.length;
  $("counts").textContent = `${visible.length} / ${selected.questions.length}件`;
  $("seek").max = duration || 1;
  $("seek").value = elapsed;
  $("seek").disabled = $("play").disabled = duration <= 0;
  $("progress").textContent = measured ? `${clockText(elapsed)} / ${clockText(duration)}` : `${Math.floor(elapsed)} / ${visible.length}問`;
  $("progress").title = measured ? "各設問の所要時間を合算した推論時間" : "時間の記録がないため設問順で再生";
  const counts = lanes.map(({ times }) => completedAt(times, elapsed));
  const key = counts.join(",");
  if (!force && shownCounts === key) return;
  shownCounts = key;
  const stats = scoreStats(counts);
  paintScores(stats);
  paintRanking(stats);
  updateMatrix(stats);
}

function buildMatrix(runs) {
  const groups = new Map();
  for (const [i, question] of visible.entries()) {
    if (!groups.has(question.category)) groups.set(question.category, []);
    groups.get(question.category).push({ question, i });
  }
  if (!runs.length || !groups.size) {
    $("grids").replaceChildren(...(runs.length ? [node("p", "empty", "条件に一致する設問がありません。")] : []));
    return;
  }
  const table = node("table", "question-matrix");
  table.setAttribute("aria-labelledby", "matrix-title");
  const columns = node("tr");
  const label = node("th", "matrix-model-col", "モデル");
  columns.append(label, ...Array.from(groups, ([category, entries]) => {
    const col = node("th", null, category);
    col.scope = "col";
    col.append(node("small", null, `${entries.length}件`));
    return col;
  }));
  const head = node("thead");
  head.append(columns);
  const body = node("tbody");
  body.append(...runs.map((run) => {
    const row = node("tr");
    row.dataset.run = run.i;
    const name = modelLabel(run);
    name.append(node("span", "compact-mark"));
    row.append(name, ...Array.from(groups.values(), (entries) => {
      const cell = node("td");
      const rail = node("div", "cells");
      rail.append(...entries.map(({ question, i }) => {
        const button = node("button", "cell");
        button.dataset.question = i;
        button.tabIndex = -1;
        run.cells[i] = button;
        paintCell(run, question, button, "pending");
        return button;
      }));
      cell.append(rail);
      return cell;
    }));
    return row;
  }));
  table.append(head, body);
  $("grids").replaceChildren(table);
}

function paintCell(run, question, button, status) {
  button.dataset.status = status;
  button.title = `${run.name} · ${question.case} · ${verdicts[status]}`;
  button.setAttribute("aria-label", button.title);
}

function updateMatrix(stats) {
  for (const { run, count, highlight } of stats) {
    if (!run.cells.length) continue;
    for (let i = Math.min(run.revealed, count); i < Math.max(run.revealed, count); i++) {
      const question = visible[i];
      paintCell(run, question, run.cells[i], i < count ? run.results[question.id].verdict : "pending");
    }
    const previous = run.cells[Math.max(0, run.highlight)];
    previous.tabIndex = -1;
    previous.classList.remove("selected");
    previous.setAttribute("aria-pressed", "false");
    const cell = run.cells[Math.max(0, highlight)];
    cell.tabIndex = 0;
    cell.classList.toggle("selected", highlight >= 0);
    cell.setAttribute("aria-pressed", highlight >= 0);
    run.revealed = count;
    run.highlight = highlight;
  }
}

function selectQuestion(button, i) {
  const lane = lanes.find((run) => run.i === Number(button.closest("tr").dataset.run));
  stop();
  elapsed = Math.max(elapsed, lane.times[i]);
  current = visible[i].id;
  paint();
  lane.cells[i].focus({ preventScroll: true });
}

function tick(now) {
  elapsed = Math.min(duration, elapsed + (now - previousFrame) * duration / replayDurationMs * Number($("speed").value));
  previousFrame = now;
  if (elapsed < duration) frame = requestAnimationFrame(tick);
  else stop();
  paint(false);
}

function validate(data) {
  if (data?.version !== 1 || !["truth200", "truth200-reference"].includes(data.id) || typeof data.title !== "string"
      || !Array.isArray(data.questions) || data.questions.length !== 200 || !Array.isArray(data.runs) || !data.runs.length
      || data.redacted !== true || data.suiteDigest !== truthDigest) {
    throw new Error("対応するTsugunami LLM Benchの結果JSONを選択してください。");
  }
  const categories = ["数理", "コード", "科学", "指示遵守"];
  if (data.questions.some((q, i) => !q || Object.keys(q).length !== 4 ||
      q.id !== "q" + String(i + 1).padStart(3, "0") || q.case !== "#" + (i + 1) ||
      q.category !== categories[Math.floor(i / 50)] || q.seed !== i + 1000)) {
    throw new Error("設問番号とseedがTruth 200の参照版に一致しません。");
  }
  const ids = new Set(data.questions.map(({ id }) => id));
  for (const run of data.runs) {
    if (!run || typeof run.name !== "string" || !run.name.trim() || !run.results || Array.isArray(run.results)
        || typeof run.results !== "object" || !run.config || !run.profile || Object.entries(run.results).some(([id, r]) =>
          !ids.has(id) || !r || !finalVerdicts.has(r.verdict) || Object.keys(r).length !== resultFields.length
          || resultFields.slice(1).some((field) => r[field] !== null && (!Number.isFinite(r[field]) || r[field] < 0)))) {
      throw new Error("計測結果の形式が一致しません。");
    }
  }
  return data;
}

function sameContent(a, b) {
  if (a === b) return true;
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  const keys = Object.keys(a);
  return keys.length === Object.keys(b).length && keys.every((key) => sameContent(a[key], b[key]));
}

function mergeRuns(records, runs) {
  const merged = new Map(records);
  for (const run of runs) {
    const previous = merged.get(run.name);
    if (previous) {
      if (!sameContent(previous.config, run.config) || !sameContent(previous.profile, run.profile)) {
        throw new Error(`「${run.name}」に異なる設定が含まれています。構成ごとに表示名を分けてください。`);
      }
      const covers = (earlier, later) => Object.entries(earlier).every(([id, row]) => sameContent(row, later[id]));
      if (!covers(previous.results, run.results)) {
        if (covers(run.results, previous.results)) continue;
        throw new Error(`「${run.name}」に異なる計測値が含まれています。計測ごとに表示名を分けてください。`);
      }
    }
    merged.set(run.name, run);
  }
  return merged;
}

$("import").addEventListener("click", () => $("files").click());
$("files").addEventListener("change", async () => {
  try {
    const files = [...$("files").files];
    if (!files.length) return;
    const personal = datasets.find(({ id }) => id === "import-truth200") ?? datasets.find(({ id }) => id === "truth200");
    let names = new Map((personal?.runs ?? []).map((run) => [run.name, run]));
    let reference;
    const warnings = [];
    for (const file of files) {
      try {
        const source = validate(JSON.parse(await file.text()));
        names = mergeRuns(names, source.runs);
        reference ??= source;
      } catch (error) {
        warnings.push(`${file.name} — ${error.message}`);
      }
    }
    if (reference) {
      datasets = datasets.filter(({ id }) => id !== "import-truth200").concat({
        ...reference, id: "import-truth200", title: "Truth 200 · 取り込んだ記録", runs: [...names.values()],
      });
      chooseDataset("import-truth200");
    }
    $("message").textContent = warnings.join("\n");
  } catch (error) {
    $("message").textContent = error.message;
  } finally {
    $("files").value = "";
  }
});
$("dataset").addEventListener("change", () => chooseDataset($("dataset").value));
$("metric-method").addEventListener("change", paint);
$("rank-mode").addEventListener("click", (event) => {
  const choice = event.target.closest("button[data-rank]");
  if (!choice || choice.dataset.rank === rankMode) return;
  rankMode = choice.dataset.rank;
  for (const button of $("rank-mode").querySelectorAll("button")) {
    button.setAttribute("aria-pressed", button === choice);
  }
  paint();
});
$("category").addEventListener("change", filter);
$("disagreement").addEventListener("change", filter);
$("grids").addEventListener("click", (event) => {
  const button = event.target.closest(".cell");
  if (button) selectQuestion(button, Number(button.dataset.question));
});
$("grids").addEventListener("keydown", (event) => {
  const button = event.target.closest(".cell");
  if (!button || !["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
  event.preventDefault();
  const i = Number(button.dataset.question);
  const target = {
    ArrowLeft: Math.max(0, i - 1),
    ArrowRight: Math.min(visible.length - 1, i + 1),
    Home: 0,
    End: visible.length - 1,
  };
  selectQuestion(button, target[event.key]);
});
$("model-picker").addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    $("model-picker").open = false;
    $("selection-label").focus();
  }
});
$("seek").addEventListener("input", () => {
  stop();
  elapsed = Number($("seek").value);
  current = null;
  paint();
});
$("play").addEventListener("click", () => {
  if (frame !== null) {
    stop();
    return;
  }
  if (elapsed >= duration) elapsed = 0;
  current = null;
  $("play").textContent = "Ⅱ 一時停止";
  previousFrame = performance.now();
  frame = requestAnimationFrame(tick);
  paint();
});

async function load() {
  try {
    const response = await fetch("/api/data");
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const payload = await response.json();
    const builtIn = payload.datasets.map(validate);
    datasets = builtIn.concat(datasets.filter((dataset) => dataset.id.startsWith("import-")));
    const requested = datasets.find(({ id }) => id === location.hash.slice(1));
    if (!selected) chooseDataset((requested ?? datasets[0]).id);
    $("message").textContent = payload.warnings.join("\n");
  } catch (error) {
    $("message").textContent = `計測記録を読み込めませんでした。 ${error.message}`;
  }
}

load();

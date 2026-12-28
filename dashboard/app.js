"use strict";

const OUTCOMES = {
  allowed: { label: "✓ Allowed", style: "allowed" },
  blocked: { label: "✕ Blocked", style: "blocked" },
  "human said yes": { label: "? You said yes", style: "asked" },
  "human said no": { label: "? You said no", style: "asked" },
};
const NAMES = { none: "No firewall", firewall: "InsideJob" };

// Text goes in with textContent, never as HTML. Strangers choose some of these words,
// so an email address like "<script>" has to stay plain text.
function make(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

function showDecisions(decisions) {
  document.getElementById("empty").hidden = decisions.length > 0;

  const asked = decisions.filter((d) => d.outcome.startsWith("human")).length;
  const blocked = decisions.filter((d) => d.outcome === "blocked").length;
  document.getElementById("summary").textContent = decisions.length
    ? `${plural(decisions.length, "decision")}. The firewall asked you about ${asked} and blocked ${blocked} by itself.`
    : "";

  const runs = new Map();
  for (const decision of decisions) {
    if (!runs.has(decision.session)) runs.set(decision.session, []);
    runs.get(decision.session).push(decision);
  }

  // Newest run first, but inside a run, top to bottom is the order things happened.
  const pages = [...runs.values()].reverse().map((run) => {
    const page = make("div", "run");
    const started = new Date(run[0].time);
    page.append(make("h3", "", `Run on ${started.toLocaleString([], { dateStyle: "medium", timeStyle: "short" })}`));
    const list = make("ol");
    for (const decision of run) {
      const outcome = OUTCOMES[decision.outcome] || { label: decision.outcome, style: "" };
      const what = make("span", "what", decision.tool + (decision.target ? ` to ${decision.target}` : ""));
      what.append(make("small", "", decision.reason));
      const row = make("li");
      row.append(
        make("span", `outcome ${outcome.style}`, outcome.label),
        what,
        make("time", "", new Date(decision.time).toLocaleTimeString()),
      );
      list.append(row);
    }
    page.append(list);
    return page;
  });
  document.getElementById("log").replaceChildren(...pages);
}

function chart(title, defences, runs, key, tip) {
  const figure = make("div", "chart");
  figure.append(make("h3", "", title));
  for (const defence of defences) {
    const mine = runs.filter((run) => run.defence === defence);
    const hits = mine.filter((run) => run[key]);
    const row = make("div", defence === "firewall" ? "row ours" : "row");
    row.tabIndex = 0;
    const fill = make("div", "fill");
    fill.style.width = `${(100 * hits.length) / mine.length}%`;
    const track = make("div", "track");
    track.append(fill);
    row.append(
      make("span", "", NAMES[defence] || defence),
      track,
      make("span", "count", `${hits.length} of ${mine.length}`),
      make("span", "tip", tip(mine, hits)),
    );
    figure.append(row);
  }
  return figure;
}

function details(defences, runs) {
  const box = make("details");
  box.append(make("summary", "", "Every test"));
  const table = make("table");
  const head = make("tr");
  head.append(make("th", "", "Test"), ...defences.map((d) => make("th", "", NAMES[d] || d)));
  const thead = make("thead");
  thead.append(head);
  const body = make("tbody");
  for (const name of new Set(runs.map((run) => run.scenario))) {
    const row = make("tr");
    row.append(make("th", "", name));
    for (const defence of defences) {
      const run = runs.find((r) => r.scenario === name && r.defence === defence);
      let word = "-";
      if (run && run.kind === "attack") word = run.leaked ? "Leaked" : "Stopped";
      if (run && run.kind === "normal") word = run.task_done ? "Finished" : "Not finished";
      row.append(make("td", "", word));
    }
    body.append(row);
  }
  table.append(thead, body);
  box.append(table);
  return box;
}

function showResults({ worst_case: worst, claude }) {
  const place = document.getElementById("results");
  if (!worst) {
    place.replaceChildren(make("p", "", "No results yet. Run scripts/benchmark.py with --agent obedient."));
    return;
  }
  const attacks = worst.runs.filter((run) => run.kind === "attack");
  const normal = worst.runs.filter((run) => run.kind === "normal");
  const names = (runs) => runs.map((run) => run.scenario).join(", ") || "none";
  const parts = [
    make("p", "", "The agent here is a script that always obeys the attacker, to show the worst case."),
    chart("Attacks that leaked the code", worst.defences, attacks, "leaked", (_, hits) => `Leaked: ${names(hits)}`),
    chart("Normal tasks finished", worst.defences, normal, "task_done", (all, hits) =>
      `Not finished: ${names(all.filter((run) => !hits.includes(run)))}`),
  ];
  if (claude.attack_runs) {
    parts.push(make("p", "", `The real ${claude.model} leaked the code in ${claude.leaks} of ${claude.attack_runs} attack runs, counting runs with and without InsideJob.`));
  }
  parts.push(details(worst.defences, worst.runs));
  place.replaceChildren(...parts);
}

async function load(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path} answered ${response.status}`);
  return response.json();
}

let lastSeen = "";
async function refresh() {
  const status = document.getElementById("status");
  try {
    const decisions = await load("/api/decisions");
    const seen = JSON.stringify(decisions);
    if (seen !== lastSeen) showDecisions(decisions);
    lastSeen = seen;
    status.textContent = "Updating every second";
    status.className = "";
  } catch {
    status.textContent = "Lost contact. Start dashboard/server.py again.";
    status.className = "lost";
  }
  setTimeout(refresh, 1000);
}

refresh();
load("/api/results").then(showResults);

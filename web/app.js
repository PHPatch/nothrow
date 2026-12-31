import {
  addressFor,
  describeMapPlayers,
  filterSlips,
  formatTime,
  isLatestRequest,
  isReplayShortcutTarget,
  ledGameBuckets,
  linePath,
  opponentSentence,
  periodRate,
  practiceRecommendation,
  replayCaption,
  resolveAddress,
  slipKindLabel,
  summarySentence,
} from "./core.js";

const $ = (selector) => document.querySelector(selector);
const elements = {
  main: $("main"), loading: $("#loading-status"), sampleNotice: $("#sample-notice"), error: $("#load-error"), picker: $("#team-picker"),
  pageTitle: $("#page-title"), slipsNav: $("#slips-nav"), practiceNav: $("#practice-nav"), opponentNav: $("#opponent-nav"),
  proofNav: $("#proof-nav"), slipsPage: $("#slips-page"), practicePage: $("#practice-page"), opponentPage: $("#opponent-page"), proofPage: $("#proof-page"),
  summary: $("#team-summary"), rates: $("#rate-comparison"), buckets: $("#led-game-buckets"),
  replayContext: $("#replay-context"), map: $("#game-map"), players: $("#map-players"), mapDescription: $("#map-player-summary"),
  replayEmpty: $("#replay-empty"), chartWrap: $("#lead-chart-wrap"), leadLine: $("#lead-line"),
  leadDot: $("#lead-dot"), leadValue: $("#lead-value"), caption: $("#replay-caption"),
  controls: $("#replay-controls"), play: $("#play-button"), slider: $("#replay-slider"),
  time: $("#time-readout"), timeEnd: $("#time-end"), kindFilter: $("#kind-filter"),
  lostFilter: $("#lost-filter"), list: $("#slip-list"), count: $("#slip-count"),
  practiceSummary: $("#practice-summary"), practicePicked: $("#practice-picked"),
  practiceKindSummary: $("#practice-kind-summary"), practiceExamples: $("#practice-examples"),
  practiceDrill: $("#practice-drill"), practiceInsufficient: $("#practice-insufficient"),
  practiceKinds: $("#practice-kinds"), practiceNote: $("#practice-note"),
  opponentPicker: $("#opponent-picker"), opponentSummary: $("#opponent-summary"),
  opponentColumns: $("#opponent-columns"), opponentPeriods: $("#opponent-periods"),
  proofAnswer: $("#proof-answer"), proofSampleNote: $("#proof-sample-note"),
  proofRateAnswer: $("#proof-rate-answer"), proofRateChart: $("#proof-rate-chart"),
  proofLossAnswer: $("#proof-loss-answer"), proofLossChart: $("#proof-loss-chart"),
  proofKinds: $("#proof-kinds"), proofPractical: $("#proof-practical"),
  proofFairness: $("#proof-fairness"), proofBuckets: $("#proof-buckets"),
};

const state = {
  source: "data", index: null, team: null, detail: null, selectedSlip: null,
  page: "slips", opponentId: null, frameIndex: 0, speed: 1, timer: null, detailRequest: 0,
};

function node(tag, className, text) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (text !== undefined) element.textContent = text;
  return element;
}

function number(value, digits = 1) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: digits }).format(Number(value) || 0);
}

function gold(value) {
  return `${number(value, 0)} gold`;
}

async function getJson(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${response.status} while loading ${path}`);
  return response.json();
}

function setLoading(loading, message = "") {
  elements.loading.hidden = !loading;
  elements.loading.textContent = message;
  elements.main.setAttribute("aria-busy", String(loading));
  if (loading) document.querySelectorAll(".page-view").forEach((page) => { page.hidden = true; });
}

function showLoadError(error) {
  setLoading(false);
  elements.error.hidden = false;
  elements.error.textContent = `Could not load team data. ${error.message}`;
  elements.summary.textContent = "No team data is available.";
}

async function loadIndex() {
  try {
    state.index = await getJson("data/index.json");
    state.source = "data";
  } catch {
    state.index = await getJson("sample/index.json");
    state.source = "sample";
  }
  elements.sampleNotice.hidden = !(state.source === "sample" || state.index.invented);
  elements.picker.replaceChildren();
  for (const team of state.index.teams || []) {
    const option = node("option", "", `${team.name} · rank ${team.rank}`);
    option.value = team.team;
    elements.picker.append(option);
  }
  if (!state.index.teams?.length) {
    setLoading(false);
    elements.error.hidden = false;
    elements.error.textContent = "There are no teams with enough led games to show yet.";
    elements.picker.disabled = true;
    elements.summary.textContent = "No team data is available.";
    return;
  }
  elements.picker.addEventListener("change", () => {
    state.opponentId = state.opponentId === elements.picker.value ? null : state.opponentId;
    const address = addressFor(state.page, elements.picker.value, state.opponentId);
    if (window.location.hash === address) applyAddress().catch(showLoadError);
    else window.location.hash = address;
  });
  elements.opponentPicker.addEventListener("change", () => {
    state.opponentId = elements.opponentPicker.value || null;
    const address = addressFor("opponent", state.team.team, state.opponentId);
    if (window.location.hash === address) applyAddress().catch(showLoadError);
    else window.location.hash = address;
  });
  window.addEventListener("hashchange", () => applyAddress().catch(showLoadError));
  await applyAddress();
}

async function chooseTeam(teamId) {
  pause();
  const team = state.index.teams.find((row) => String(row.team) === String(teamId));
  if (!team) return;
  state.team = team;
  state.detail = null;
  elements.picker.value = state.team.team;
  const file = state.team.file || `team-${encodeURIComponent(state.team.team)}.json`;
  const request = ++state.detailRequest;
  setLoading(true, `Loading ${state.team.name} data…`);
  elements.error.hidden = true;
  try {
    const detail = await getJson(`${state.source}/${file}`);
    if (!isLatestRequest(request, state.detailRequest) || String(state.team?.team) !== String(teamId)) return;
    state.detail = detail;
  } catch (error) {
    if (!isLatestRequest(request, state.detailRequest)) return;
    throw error;
  }
  setLoading(false);
  state.selectedSlip = null;
  state.frameIndex = 0;
  renderOverview();
  renderSlipList(true);
  renderPages();
}

async function applyAddress() {
  if (!state.index?.teams?.length) return;
  const route = resolveAddress(window.location.hash, state.index.teams, state.team?.team);
  if (!route.team) return;
  if (window.location.hash !== route.canonical) window.history.replaceState(null, "", route.canonical);
  state.page = route.page;
  state.opponentId = route.opponent?.team ?? null;
  if (!state.team || String(state.team.team) !== String(route.team.team) || !state.detail) await chooseTeam(route.team.team);
  else renderPages();
}

function renderPages() {
  const pages = {
    slips: { title: "Slips", element: elements.slipsPage, nav: elements.slipsNav },
    practice: { title: "What to practice", element: elements.practicePage, nav: elements.practiceNav },
    opponent: { title: "Next opponent", element: elements.opponentPage, nav: elements.opponentNav },
    proof: { title: "Proof", element: elements.proofPage, nav: elements.proofNav },
  };
  for (const [name, page] of Object.entries(pages)) {
    const active = name === state.page;
    page.element.hidden = !active;
    if (active) page.nav.setAttribute("aria-current", "page");
    else page.nav.removeAttribute("aria-current");
    page.nav.href = addressFor(name, state.team.team, name === "opponent" ? state.opponentId : null);
  }
  elements.pageTitle.textContent = pages[state.page].title;
  document.title = `${pages[state.page].title} — Hold the Lead`;
  elements.picker.value = state.team.team;
  renderPractice();
  renderOpponent();
  renderProof();
}

function proofPercent(value) {
  return value === null || value === undefined ? "not available" : `${number(Number(value) * 100, 0)}%`;
}

function proofResultText(question, teamCount) {
  if (!question || question.p === null || question.p === undefined) {
    const reason = teamCount ? `There was not enough variation to test across ${teamCount} teams.` : "There were not enough eligible teams to test this.";
    return `${question?.answer || "We could not show it"}. ${reason}`;
  }
  const correlation = Number(question.correlation);
  const r = Number.isFinite(correlation) ? correlation.toFixed(2) : "not available";
  return `${question.answer}. Across ${teamCount} teams, correlation was ${r}; permutation p = ${Number(question.p).toFixed(4)}.`;
}

function proofKindName(kind) {
  return slipKindLabel(kind);
}

function renderProofScatter(container, question, title) {
  container.replaceChildren();
  const points = question?.points || [];
  if (!points.length) {
    container.append(node("p", "proof-note", "Not enough eligible teams to draw this chart."));
    return;
  }
  const width = 320;
  const height = 220;
  const left = 42;
  const top = 12;
  const plotWidth = 258;
  const plotHeight = 158;
  const maximum = Math.max(0, ...points.flatMap((point) => [Number(point.earlier) || 0, Number(point.later) || 0])) || 1;
  const svg = svgElement("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "proof-scatter",
    role: "img",
    "aria-label": `${title}: earlier half across, later half up. The picked team is circled.`,
  });
  const axis = svgElement("path", {
    d: `M ${left} ${top} V ${top + plotHeight} H ${left + plotWidth}`,
    class: "proof-axis",
  });
  svg.append(axis);
  const xLabel = svgElement("text", { x: left + plotWidth / 2, y: 207, class: "proof-axis-label", "text-anchor": "middle" });
  xLabel.textContent = "Earlier half";
  const yLabel = svgElement("text", {
    x: 12,
    y: top + plotHeight / 2,
    class: "proof-axis-label",
    "text-anchor": "middle",
    transform: `rotate(-90 12 ${top + plotHeight / 2})`,
  });
  yLabel.textContent = "Later half";
  svg.append(xLabel, yLabel);
  for (const point of points) {
    const selected = String(point.team) === String(state.team?.team);
    const x = left + (Number(point.earlier) || 0) / maximum * plotWidth;
    const y = top + plotHeight - (Number(point.later) || 0) / maximum * plotHeight;
    if (selected) svg.append(svgElement("circle", { cx: x, cy: y, r: 8, class: "proof-point-ring" }));
    const dot = svgElement("circle", { cx: x, cy: y, r: selected ? 4.5 : 3.5, class: `proof-point${selected ? " picked" : ""}` });
    const label = svgElement("title");
    label.textContent = `${point.name}: earlier ${number(point.earlier, 2)}, later ${number(point.later, 2)}${selected ? " (picked team)" : ""}`;
    dot.append(label);
    svg.append(dot);
  }
  container.append(svg, node("p", "proof-note", "The picked team is circled when it is in this test."));
}

function renderProof() {
  if (!state.index || !state.team) return;
  const proof = state.index.proof || {};
  const teamCount = Number(proof.eligible_teams) || 0;
  const rateAnswer = proof.rate?.answer || "We could not show it";
  const lossAnswer = proof.led_loss?.answer || "We could not show it";
  const statements = [
    rateAnswer === "yes" ? "Slip rate carried over." : "We could not show that slip rate carries over.",
    lossAnswer === "yes" ? "The share of led games lost carried over." : "We could not show that the share of led games lost carries over.",
  ];
  elements.proofAnswer.textContent = statements.join(" ");
  elements.proofSampleNote.textContent = teamCount
    ? `This split includes ${teamCount} teams with at least ${proof.minimum_led_games} led games overall and ${proof.minimum_half_led_games} in each half.`
    : "There are not enough teams with led games in both halves to test carryover.";
  elements.proofRateAnswer.textContent = proofResultText(proof.rate, teamCount);
  elements.proofLossAnswer.textContent = proofResultText(proof.led_loss, teamCount);
  renderProofScatter(elements.proofRateChart, proof.rate, "Slip rate");
  renderProofScatter(elements.proofLossChart, proof.led_loss, "Share of led games lost");

  elements.proofKinds.replaceChildren();
  for (const item of proof.kinds || []) {
    elements.proofKinds.append(node("li", "", `${proofKindName(item.kind)}: ${proofResultText(item, teamCount)}`));
  }

  const practical = proof.practical;
  if (!practical?.available) {
    elements.proofPractical.textContent = "There are not enough eligible teams to compare the highest-rate third with the lowest-rate third.";
  } else {
    const describe = (label, group) => `${label} (${group.team_names.join(", ")}) lost ${group.led_lost} of ${group.games_led} led games (${proofPercent(group.share)}).`;
    elements.proofPractical.textContent = `${describe("Highest earlier slip-rate third", practical.high)} ${describe("Lowest earlier slip-rate third", practical.low)}`;
  }

  elements.proofFairness.textContent = `We removed the part predicted by each team's earlier overall win share using simple least squares on both halves. ${proofResultText(proof.fairness, teamCount)}`;

  elements.proofBuckets.replaceChildren();
  for (const item of proof.slip_buckets || []) {
    const row = node("div", "proof-bucket");
    const won = item.share_won === null ? "No led games in this group." : `${item.won} of ${item.games} won (${proofPercent(item.share_won)}).`;
    row.append(node("strong", "", `${item.bucket} ${item.bucket === "1" ? "slip" : "slips"}`), node("span", "", won));
    elements.proofBuckets.append(row);
  }
}

const DRILLS = {
  fight: [
    ["Setup", "Scrim from a 3,000 gold lead at 25:00; the opponent forces a fight at the next objective."],
    ["Goal", "Do not fight until all five are in place."],
    ["How to score it", "Point for the leading team each time it takes the objective or walks away with four or more alive."],
  ],
  "caught-objective": [
    ["Setup", "90 seconds before Baron or dragon, the leading team sets up."],
    ["Goal", "Nobody alone past the river."],
    ["How to score it", "Lose a point for each death before the objective appears."],
  ],
  caught: [
    ["Setup", "The leading team pushes side lanes for five minutes."],
    ["Goal", "No death without a trade."],
    ["How to score it", "Lose a point for each solo death."],
  ],
  objective: [
    ["Setup", "The opponent starts Baron or dragon at a time the leading team does not know."],
    ["Goal", "See it and contest or trade within 10 seconds."],
    ["How to score it", "Award a point for each contest or trade started within 10 seconds."],
  ],
  map: [
    ["Setup", "The leading team plays for five minutes without fighting."],
    ["Goal", "Lose no more than one tower and keep the lead."],
    ["How to score it", "Award a point if both goals are met; lose a point for each extra tower or the lead lost."],
  ],
};

function renderPractice() {
  if (!state.detail || !state.team) return;
  const slips = state.detail.slips || [];
  const recommendation = practiceRecommendation(slips);
  elements.practiceSummary.textContent = `${state.team.name} · ${slips.length} ${slips.length === 1 ? "slip" : "slips"} in the data.`;
  elements.practicePicked.hidden = !recommendation.enough;
  elements.practiceInsufficient.hidden = recommendation.enough;
  const source = state.source === "sample" || state.index.invented ? "invented" : "real";
  elements.practiceNote.textContent = recommendation.enough
    ? `The drill is our suggestion. The slips are from ${source} matches.`
    : `The slips are from ${source} matches.`;
  elements.practiceExamples.replaceChildren();
  elements.practiceKinds.replaceChildren();
  if (!recommendation.enough) {
    if (!recommendation.kinds.length) {
      elements.practiceKinds.append(node("li", "", "No slips were found for this team."));
    }
    for (const kind of recommendation.kinds) {
      elements.practiceKinds.append(node("li", "", `${slipKindLabel(kind.kind)} · ${kind.count} ${kind.count === 1 ? "slip" : "slips"} · ${gold(kind.gold)}`));
    }
    return;
  }
  elements.practiceKindSummary.textContent = `${slipKindLabel(recommendation.kind)} cost ${gold(recommendation.gold)} across ${recommendation.count} ${recommendation.count === 1 ? "slip" : "slips"}.`;
  for (const slip of recommendation.examples) {
    const example = node("li", "practice-example");
    const game = `Game ${slip.game ?? "?"}${slip.opponent ? ` vs ${slip.opponent}` : ""}`;
    example.append(node("strong", "", `${game} · ${formatTime(slip.start)}`));
    example.append(node("span", "", slip.text || detailsFor(slip)));
    elements.practiceExamples.append(example);
  }
  elements.practiceDrill.replaceChildren(node("h2", "", `${slipKindLabel(recommendation.kind)} drill`));
  for (const [label, text] of DRILLS[recommendation.kind] || []) {
    const line = node("p", "drill-line");
    line.append(node("strong", "", `${label}: `), document.createTextNode(text));
    elements.practiceDrill.append(line);
  }
}

function renderOpponent() {
  if (!state.team || !state.index) return;
  const opponents = (state.index.teams || []).filter((team) => String(team.team) !== String(state.team.team));
  const opponent = opponents.find((team) => String(team.team) === String(state.opponentId)) || opponents[0];
  state.opponentId = opponent?.team ?? null;
  elements.opponentPicker.replaceChildren();
  for (const team of opponents) {
    const option = node("option", "", team.name);
    option.value = team.team;
    elements.opponentPicker.append(option);
  }
  elements.opponentPicker.disabled = !opponent;
  elements.opponentPicker.value = opponent?.team ?? "";
  elements.opponentColumns.replaceChildren();
  elements.opponentPeriods.replaceChildren();
  if (!opponent) {
    elements.opponentSummary.textContent = "There is no other team available to compare.";
    return;
  }
  elements.opponentSummary.textContent = opponentSentence(opponent, state.index.league || {});
  for (const team of [state.team, opponent]) {
    const column = node("section", "opponent-column");
    const rate = Number(team.rate) || 0;
    const slips = Number(team.slips) || 0;
    const leadMinutes = Number(team.lead_minutes) || 0;
    column.append(
      node("h2", "", team.name),
      node("p", "opponent-rate", `${number(rate, 1)} slips per 10 lead minutes`),
      node("p", "", `${number(slips, 0)} ${slips === 1 ? "slip" : "slips"} across ${number(leadMinutes, 1)} lead minutes.`),
      node("p", "", `Lost ${number(team.led_lost, 0)} of ${number(team.games_led, 0)} games it led.`),
    );
    elements.opponentColumns.append(column);
  }
  const periods = opponent.periods || [];
  if (!periods.length) {
    elements.opponentPeriods.append(node("p", "", "Period data is not available."));
    return;
  }
  const labels = ["12–20 minutes", "20–25 minutes", "25–30 minutes", "30+ minutes"];
  periods.forEach((period, index) => {
    const row = node("div", "period-row");
    const slips = Number(period.slips) || 0;
    const minutes = Number(period.lead_minutes) || 0;
    const rate = periodRate(period);
    row.append(
      node("strong", "period-label", labels[index] || period.period),
      node("span", "period-count", `${number(slips, 0)} ${slips === 1 ? "slip" : "slips"}`),
      node("span", "period-rate", rate === null
        ? `Too few lead minutes for a rate (${number(minutes, 1)} lead minutes).`
        : `${number(minutes, 1)} lead minutes · ${number(rate, 1)} slips per 10 lead minutes`),
    );
    elements.opponentPeriods.append(row);
  });
}

function renderOverview() {
  const team = state.team;
  elements.summary.textContent = summarySentence(team);
  elements.rates.replaceChildren();
  const rows = [team, state.index.league].filter(Boolean);
  const maximum = Math.max(0.1, ...rows.map((row) => Number(row.rate) || 0));
  for (const row of rows) {
    const league = row.team === "league";
    const line = node("div", `rate-row${league ? " league" : ""}`);
    const label = node("span", "rate-name", league ? "League" : row.name);
    const track = node("div", "rate-track");
    track.setAttribute("aria-hidden", "true");
    const fill = node("div", "rate-fill");
    fill.style.width = `${Math.max(0, (Number(row.rate) || 0) / maximum * 100)}%`;
    track.append(fill);
    const slipCount = Number(row.slips) || 0;
    const figure = node("span", "rate-figure", `${number(slipCount, 0)} ${slipCount === 1 ? "slip" : "slips"} / ${number(row.lead_minutes, 1)} lead min · ${number(row.rate, 1)} per 10 min`);
    line.append(label, track, figure);
    elements.rates.append(line);
  }
  elements.buckets.replaceChildren();
  for (const item of ledGameBuckets(team)) {
    const bucket = node("div", "bucket");
    bucket.append(
      node("span", "bucket-label", `${item.bucket} ${item.bucket === "1" ? "slip" : "slips"}`),
      node("strong", "bucket-count", String(item.count)),
      node("span", "bucket-outcome", `${item.won} won · ${item.lost} lost`),
    );
    elements.buckets.append(bucket);
  }
}

function titleCase(value) {
  return String(value || "unknown").replaceAll("-", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function detailsFor(slip) {
  const deaths = slip.deaths?.length || 0;
  const taken = [...new Set((slip.taken || []).map((event) => titleCase(event.kind)))];
  const reasons = [];
  if (deaths) reasons.push(`${deaths} ${deaths === 1 ? "death" : "deaths"}`);
  if (taken.length) reasons.push(taken.join(", "));
  return `${gold(slip.lead_before)} → ${gold(slip.lead_after)} · lost ${gold(slip.lost)} · ${slipKindLabel(slip.kind)}${reasons.length ? ` · ${reasons.join(" · ")}` : ""}`;
}

function renderSlipList(selectDefault = false) {
  const slips = state.detail?.slips || [];
  const visible = filterSlips(slips, elements.kindFilter.value, elements.lostFilter.checked);
  if (selectDefault || !visible.includes(state.selectedSlip)) {
    const previousSlip = state.selectedSlip;
    state.selectedSlip = visible.find((slip) => slip.frames?.length) || visible[0] || null;
    state.frameIndex = 0;
    if (previousSlip !== state.selectedSlip) pause();
  }
  elements.count.textContent = `${visible.length} of ${slips.length} slips`;
  elements.list.replaceChildren();
  if (!visible.length) {
    elements.list.append(node("p", "no-slips", slips.length ? "No slips match these filters." : "No slips were found for this team."));
  } else {
    for (const slip of visible) {
      const button = node("button", "slip-entry");
      button.type = "button";
      button.setAttribute("aria-pressed", String(slip === state.selectedSlip));
      const heading = node("div", "slip-entry-title");
      heading.append(
        node("strong", "", `${formatTime(slip.start)} vs ${slip.opponent}`),
        node("span", "", slip.won ? "Won" : "Lost"),
      );
      const metadata = [slip.date || "Date not recorded", `Game ${slip.game ?? "?"}`, `${titleCase(slip.side)} side`];
      if (slip.event) metadata.push(`Event ${slip.event}`);
      button.append(
        heading,
        node("p", "slip-meta", metadata.join(" · ")),
        node("p", "slip-detail", detailsFor(slip)),
        node("p", "", slip.text || "Lead dropped by 1,500 gold or more."),
      );
      button.addEventListener("click", () => {
        state.selectedSlip = slip;
        state.frameIndex = 0;
        pause();
        renderSlipList();
      });
      elements.list.append(button);
    }
  }
  renderReplay();
}

function frameList() {
  return state.selectedSlip?.frames || [];
}

function gameContext(slip) {
  const gameId = slip.game_id === null || slip.game_id === undefined ? "None" : String(slip.game_id);
  return state.detail.games?.[gameId] || {};
}

function opposingTeamId(slip) {
  const teamId = String(state.detail.team);
  return Object.keys(gameContext(slip).teams || {}).find((id) => id !== teamId);
}

function leadAtFrame(frame, slip) {
  const teamId = String(state.detail.team);
  const otherId = opposingTeamId(slip);
  const ourGold = frame.gold?.[teamId];
  const otherGold = frame.gold?.[otherId];
  return Number.isFinite(ourGold) && Number.isFinite(otherGold) ? ourGold - otherGold : null;
}

function mapPoint(x, y) {
  return {
    x: 28 + (Number(x) - 300) / (16000 - 300) * 584,
    y: 612 - (Number(y) - 200) / (16000 - 200) * 584,
  };
}

function svgElement(tag, attributes = {}) {
  const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, value);
  return element;
}

function renderPlayers(frame, slip) {
  elements.players.replaceChildren();
  const studiedTeam = String(state.detail.team);
  const context = gameContext(slip);
  const players = context.players || {};
  elements.mapDescription.textContent = describeMapPlayers(frame, players, context.teams || {}, studiedTeam);
  for (const [playerId, position] of Object.entries(frame.players || {})) {
    const player = players[playerId];
    if (!player) continue;
    let coordinates = position;
    if ((!Number.isFinite(coordinates?.x) || !Number.isFinite(coordinates?.y)) && position?.alive === false) {
      const death = (slip.deaths || []).find((item) => item.name === player.name && item.at && item.t <= frame.t);
      if (death) coordinates = death.at;
    }
    if (!Number.isFinite(coordinates?.x) || !Number.isFinite(coordinates?.y)) continue;
    const point = mapPoint(coordinates.x, coordinates.y);
    const group = svgElement("g", { "aria-label": `${player.name || player.champion || "Player"}${position.alive === false ? ", dead" : ""}` });
    const studied = String(player.team) === studiedTeam;
    if (position.alive === false) {
      group.append(
        svgElement("line", { x1: point.x - 8, y1: point.y - 8, x2: point.x + 8, y2: point.y + 8, class: `player-dead${studied ? " studied" : ""}` }),
        svgElement("line", { x1: point.x + 8, y1: point.y - 8, x2: point.x - 8, y2: point.y + 8, class: `player-dead${studied ? " studied" : ""}` }),
      );
    } else {
      const classes = `player-shape player-${player.side === "blue" ? "blue" : "red"}${studied ? " studied" : ""}`;
      const shape = player.side === "blue"
        ? svgElement("circle", { cx: point.x, cy: point.y, r: 19, class: classes })
        : svgElement("polygon", { points: `${point.x},${point.y - 22} ${point.x + 22},${point.y} ${point.x},${point.y + 22} ${point.x - 22},${point.y}`, class: classes });
      const initials = svgElement("text", { x: point.x, y: point.y, class: "player-initials" });
      initials.textContent = String(player.champion || player.name || "?").slice(0, 2);
      group.append(shape, initials);
    }
    elements.players.append(group);
  }
}

function eventCaption(frame, slip) {
  if (!frame.events?.length) {
    const lead = leadAtFrame(frame, slip);
    return `${formatTime(frame.t)} · ${lead === null ? "Match replay" : `${number(lead, 0)} gold lead`}`;
  }
  const context = gameContext(slip);
  return replayCaption(frame.events, frame.t, context.players || {}, context.teams || {});
}

function renderGoldLine(slip, frames) {
  const values = frames.map((frame) => leadAtFrame(frame, slip));
  const known = values.filter((value) => value !== null);
  if (!known.length) {
    elements.leadLine.setAttribute("d", "");
    elements.leadDot.setAttribute("visibility", "hidden");
    elements.leadValue.textContent = "Not recorded";
    return;
  }
  const scale = Math.max(100, ...known.map((value) => Math.abs(value)));
  const points = values.map((value, index) => {
    if (value === null) return null;
    return { x: 20 + (frames.length < 2 ? 300 : index / (frames.length - 1) * 600), y: 46 - value / scale * 36, value };
  });
  elements.leadLine.setAttribute("d", linePath(points.map((point) => point ? [point.x, point.y] : null)));
  const current = points[Math.min(state.frameIndex, points.length - 1)];
  if (current) {
    elements.leadDot.setAttribute("cx", current.x);
    elements.leadDot.setAttribute("cy", current.y);
    elements.leadDot.setAttribute("visibility", "visible");
    const sign = current.value > 0 ? "+" : current.value < 0 ? "−" : "";
    elements.leadValue.textContent = `${sign}${number(Math.abs(current.value), 0)} gold`;
  } else {
    elements.leadDot.setAttribute("visibility", "hidden");
    elements.leadValue.textContent = "Not recorded";
  }
}

function renderFrame() {
  const slip = state.selectedSlip;
  const frames = frameList();
  if (!slip || !frames.length) return;
  state.frameIndex = Math.max(0, Math.min(state.frameIndex, frames.length - 1));
  const frame = frames[state.frameIndex];
  renderPlayers(frame, slip);
  renderGoldLine(slip, frames);
  elements.slider.max = String(frames.length - 1);
  elements.slider.value = String(state.frameIndex);
  elements.time.textContent = formatTime(frame.t);
  elements.timeEnd.textContent = formatTime(frames.at(-1).t);
  elements.caption.textContent = eventCaption(frame, slip);
}

function renderReplay() {
  const slip = state.selectedSlip;
  const frames = frameList();
  if (!slip) {
    elements.map.hidden = true;
    elements.chartWrap.hidden = true;
    elements.controls.hidden = true;
    elements.replayEmpty.hidden = false;
    elements.replayEmpty.textContent = "No slips to replay for this team.";
    elements.replayContext.textContent = "";
    elements.caption.textContent = "Choose another team or check the filters.";
    return;
  }
  elements.replayContext.textContent = `${slip.date || "Date not recorded"} · Game ${slip.game ?? "?"}`;
  if (!frames.length) {
    elements.map.hidden = true;
    elements.chartWrap.hidden = true;
    elements.controls.hidden = true;
    elements.replayEmpty.hidden = false;
    elements.replayEmpty.textContent = "Replay not included in the demo.";
    elements.caption.textContent = slip.text || detailsFor(slip);
    return;
  }
  elements.replayEmpty.hidden = true;
  elements.map.hidden = false;
  elements.chartWrap.hidden = false;
  elements.controls.hidden = false;
  renderFrame();
}

function pause() {
  if (state.timer !== null) window.clearInterval(state.timer);
  state.timer = null;
  elements.play.textContent = "Play";
  elements.play.setAttribute("aria-label", "Play replay");
}

function play() {
  const frames = frameList();
  if (!frames.length) return;
  if (state.frameIndex >= frames.length - 1) state.frameIndex = 0;
  pause();
  elements.play.textContent = "Pause";
  elements.play.setAttribute("aria-label", "Pause replay");
  renderFrame();
  state.timer = window.setInterval(() => {
    if (state.frameIndex >= frames.length - 1) {
      pause();
      return;
    }
    state.frameIndex += 1;
    renderFrame();
  }, 1000 / state.speed);
}

function setSpeed(speed) {
  state.speed = speed;
  document.querySelectorAll("[data-speed]").forEach((button) => {
    button.setAttribute("aria-pressed", String(Number(button.dataset.speed) === speed));
  });
  if (state.timer !== null) play();
}

function installControls() {
  elements.play.addEventListener("click", () => state.timer === null ? play() : pause());
  elements.slider.addEventListener("input", () => {
    pause();
    state.frameIndex = Number(elements.slider.value);
    renderFrame();
  });
  document.querySelectorAll("[data-speed]").forEach((button) => {
    button.addEventListener("click", () => setSpeed(Number(button.dataset.speed)));
  });
  elements.kindFilter.addEventListener("change", () => renderSlipList());
  elements.lostFilter.addEventListener("change", () => renderSlipList());
  document.addEventListener("keydown", (event) => {
    if (!isReplayShortcutTarget(event.target)) return;
    const frames = frameList();
    if (!frames.length) return;
    if (event.code === "Space") {
      event.preventDefault();
      state.timer === null ? play() : pause();
    } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      pause();
      state.frameIndex = Math.max(0, Math.min(frames.length - 1, state.frameIndex + (event.key === "ArrowRight" ? 1 : -1)));
      renderFrame();
    } else if (["1", "2", "4"].includes(event.key)) {
      setSpeed(Number(event.key));
    }
  });
}

installControls();
loadIndex().catch(showLoadError);
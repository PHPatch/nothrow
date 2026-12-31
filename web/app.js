import {
  addressFor,
  defaultTeam,
  filterSlips,
  formatTime,
  ledGameBuckets,
  opponentSentence,
  parseAddress,
  periodRate,
  practiceRecommendation,
  summarySentence,
} from "./core.js";

const $ = (selector) => document.querySelector(selector);
const elements = {
  sampleNotice: $("#sample-notice"), error: $("#load-error"), picker: $("#team-picker"),
  pageTitle: $("#page-title"), slipsNav: $("#slips-nav"), practiceNav: $("#practice-nav"), opponentNav: $("#opponent-nav"),
  slipsPage: $("#slips-page"), practicePage: $("#practice-page"), opponentPage: $("#opponent-page"),
  summary: $("#team-summary"), rates: $("#rate-comparison"), buckets: $("#led-game-buckets"),
  replayContext: $("#replay-context"), map: $("#game-map"), players: $("#map-players"),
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
};

const state = {
  source: "data", index: null, team: null, detail: null, selectedSlip: null,
  page: "slips", opponentId: null, frameIndex: 0, speed: 1, timer: null,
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
    elements.error.hidden = false;
    elements.error.textContent = "There are no teams with enough led games to show yet.";
    elements.picker.disabled = true;
    elements.summary.textContent = "No team data is available.";
    return;
  }
  elements.picker.addEventListener("change", () => {
    state.opponentId = state.opponentId === elements.picker.value ? null : state.opponentId;
    const address = addressFor(state.page, elements.picker.value, state.opponentId);
    window.location.hash = address;
    if (window.location.hash === address) applyAddress();
  });
  elements.opponentPicker.addEventListener("change", () => {
    state.opponentId = elements.opponentPicker.value || null;
    const address = addressFor("opponent", state.team.team, state.opponentId);
    window.location.hash = address;
    if (window.location.hash === address) applyAddress();
  });
  window.addEventListener("hashchange", () => applyAddress());
  await applyAddress();
}

async function chooseTeam(teamId) {
  pause();
  state.team = state.index.teams.find((team) => String(team.team) === String(teamId));
  if (!state.team) return;
  elements.picker.value = state.team.team;
  const file = state.team.file || `team-${encodeURIComponent(state.team.team)}.json`;
  state.detail = await getJson(`${state.source}/${file}`);
  state.selectedSlip = null;
  state.frameIndex = 0;
  renderOverview();
  renderSlipList(true);
  renderPages();
}

async function applyAddress() {
  if (!state.index?.teams?.length) return;
  const route = parseAddress(window.location.hash);
  const team = state.index.teams.find((row) => String(row.team) === String(route.team))
    || state.team
    || defaultTeam(state.index.teams);
  if (!route.team) window.history.replaceState(null, "", addressFor(route.page, team.team, route.opponent));
  state.page = route.page;
  const otherTeams = state.index.teams.filter((row) => String(row.team) !== String(team.team));
  const opponent = otherTeams.find((row) => String(row.team) === String(route.opponent)) || otherTeams[0] || null;
  state.opponentId = opponent?.team ?? null;
  if (!state.team || String(state.team.team) !== String(team.team)) await chooseTeam(team.team);
  else renderPages();
}

function renderPages() {
  const pages = {
    slips: { title: "Slips", element: elements.slipsPage, nav: elements.slipsNav },
    practice: { title: "What to practice", element: elements.practicePage, nav: elements.practiceNav },
    opponent: { title: "Next opponent", element: elements.opponentPage, nav: elements.opponentNav },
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
      elements.practiceKinds.append(node("li", "", `${titleCase(kind.kind)} · ${kind.count} ${kind.count === 1 ? "slip" : "slips"} · ${gold(kind.gold)}`));
    }
    return;
  }
  elements.practiceKindSummary.textContent = `${titleCase(recommendation.kind)} cost ${gold(recommendation.gold)} across ${recommendation.count} ${recommendation.count === 1 ? "slip" : "slips"}.`;
  for (const slip of recommendation.examples) {
    const example = node("li", "practice-example");
    const game = `Game ${slip.game ?? "?"}${slip.opponent ? ` vs ${slip.opponent}` : ""}`;
    example.append(node("strong", "", `${game} · ${formatTime(slip.start)}`));
    example.append(node("span", "", slip.text || detailsFor(slip)));
    elements.practiceExamples.append(example);
  }
  elements.practiceDrill.replaceChildren(node("h2", "", `${titleCase(recommendation.kind)} drill`));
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
  return `${gold(slip.lead_before)} → ${gold(slip.lead_after)} · lost ${gold(slip.lost)} · ${titleCase(slip.kind)}${reasons.length ? ` · ${reasons.join(" · ")}` : ""}`;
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
  const players = gameContext(slip).players || {};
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
  const event = frame.events?.[0];
  if (!event) {
    const lead = leadAtFrame(frame, slip);
    return `${formatTime(frame.t)} · ${lead === null ? "Match replay" : `${number(lead, 0)} gold lead`}`;
  }
  const context = gameContext(slip);
  const names = context.players || {};
  const teams = context.teams || {};
  const teamName = teams[String(event.team)]?.name || "A team";
  const time = formatTime(event.t ?? frame.t);
  if (event.kind === "kill") {
    return `${time} ${names[event.killer]?.name || "A player"} takes down ${names[event.victim]?.name || "an opponent"}`;
  }
  if (["baron", "dragon", "elder", "atakhan", "herald"].includes(event.kind)) {
    const object = { baron: "Baron", dragon: "Dragon", elder: "Elder dragon", atakhan: "Atakhan", herald: "Rift Herald" }[event.kind];
    return `${time} ${teamName} takes ${object}`;
  }
  if (event.kind === "tower") return `${time} ${teamName} takes a tower`;
  return `${time} ${teamName} makes a play`;
}

function renderGoldLine(slip, frames) {
  const values = frames.map((frame) => leadAtFrame(frame, slip));
  const known = values.filter((value) => value !== null);
  if (!known.length) {
    elements.leadLine.setAttribute("points", "");
    elements.leadDot.setAttribute("visibility", "hidden");
    elements.leadValue.textContent = "Not recorded";
    return;
  }
  const scale = Math.max(100, ...known.map((value) => Math.abs(value)));
  const points = values.map((value, index) => {
    if (value === null) return null;
    return { x: 20 + (frames.length < 2 ? 300 : index / (frames.length - 1) * 600), y: 46 - value / scale * 36, value };
  });
  elements.leadLine.setAttribute("points", points.filter(Boolean).map(({ x, y }) => `${x},${y}`).join(" "));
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
    if (event.target instanceof HTMLInputElement || event.target instanceof HTMLSelectElement || event.target?.isContentEditable) return;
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
loadIndex().catch((error) => {
  elements.error.hidden = false;
  elements.error.textContent = `Could not load team data. ${error.message}`;
  elements.summary.textContent = "No team data is available.";
});
import { filterSlips, formatTime, ledGameBuckets, summarySentence } from "./core.js";

const $ = (selector) => document.querySelector(selector);
const elements = {
  sampleNotice: $("#sample-notice"), error: $("#load-error"), picker: $("#team-picker"),
  summary: $("#team-summary"), rates: $("#rate-comparison"), buckets: $("#led-game-buckets"),
  replayContext: $("#replay-context"), map: $("#game-map"), players: $("#map-players"),
  replayEmpty: $("#replay-empty"), chartWrap: $("#lead-chart-wrap"), leadLine: $("#lead-line"),
  leadDot: $("#lead-dot"), leadValue: $("#lead-value"), caption: $("#replay-caption"),
  controls: $("#replay-controls"), play: $("#play-button"), slider: $("#replay-slider"),
  time: $("#time-readout"), timeEnd: $("#time-end"), kindFilter: $("#kind-filter"),
  lostFilter: $("#lost-filter"), list: $("#slip-list"), count: $("#slip-count"),
};

const state = {
  source: "data", index: null, team: null, detail: null, selectedSlip: null,
  frameIndex: 0, speed: 1, timer: null,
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
  elements.picker.addEventListener("change", () => chooseTeam(elements.picker.value));
  await chooseTeam(state.index.teams[0].team);
}

async function chooseTeam(teamId) {
  pause();
  state.team = state.index.teams.find((team) => String(team.team) === String(teamId));
  if (!state.team) return;
  const file = state.team.file || `team-${encodeURIComponent(state.team.team)}.json`;
  state.detail = await getJson(`${state.source}/${file}`);
  state.selectedSlip = null;
  state.frameIndex = 0;
  renderOverview();
  renderSlipList(true);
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
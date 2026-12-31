import {
  addressFor,
  aliveHeadcountCaption,
  assignPlayerInitials,
  episodeDetails,
  episodeFilmAction,
  episodeOpponentSentence,
  episodeOutcomeLines,
  episodeTakeLine,
  displayTeamName,
  describeMapPlayers,
  filterSlips,
  formatRate,
  formatTime,
  interpolateReplayFrame,
  isLatestRequest,
  isReplayShortcutTarget,
  linePath,
  mapPoint,
  orderedEpisodeCases,
  opponentSentence,
  printWithFallback,
  prioritizedEpisodeReplays,
  proofLedLossAnswer,
  recentFirstSlips,
  replayFirstSlips,
  recentOpponent,
  replayMarkers,
  replayMarkerLayout,
  replayCaption,
  resolveAddress,
  slipKindLabel,
  summarySentence,
  separatePoints,
  towerPositions,
  visibleTowerIds,
} from "./core.js";

const $ = (selector) => document.querySelector(selector);
const elements = {
  main: $("main"), loading: $("#loading-status"), sampleNotice: $("#sample-notice"), error: $("#load-error"), picker: $("#team-picker"),
  pageTitle: $("#page-title"), brandTagline: $("#brand-tagline"), lessonsNav: $("#lessons-nav"), slipsNav: $("#slips-nav"), practiceNav: $("#practice-nav"), opponentNav: $("#opponent-nav"),
  proofNav: $("#proof-nav"), builtNav: $("#built-nav"), lessonsPage: $("#lessons-page"), slipsPage: $("#slips-page"), practicePage: $("#practice-page"), opponentPage: $("#opponent-page"), proofPage: $("#proof-page"), builtPage: $("#built-page"), builtStats: $("#built-project-stats"),
  lessonsHeadline: $("#lessons-headline"), lessonBaronPicture: $("#lesson-baron-picture"),
  lessonEpisodePicture: $("#lesson-episode-picture"), lessonScope: $("#lesson-scope"),
  lessonEpisodeSummary: $("#lesson-episode-summary"), lessonEpisodeNote: $("#lesson-episode-note"),
  lessonHeadcountScope: $("#lesson-headcount-scope"), lessonFilmAction: $("#lesson-film-action"),
  lessonTimeSentence: $("#lesson-time-sentence"), lessonTimeTable: $("#lesson-episode-table"),
  lessonSlipSentence: $("#lesson-slip-sentence"), lessonSlipTable: $("#lesson-slip-table"),
  slipKindStrip: $("#slip-kind-strip"), slipKindContext: $("#slip-kind-context"),
  summary: $("#team-summary"), rateSentence: $("#rate-sentence"),
  replayTitle: $("#replay-title"), replayContext: $("#replay-context"), map: $("#game-map"), players: $("#map-players"), towers: $("#map-towers"), mapDescription: $("#map-player-summary"),
  playerList: $("#map-player-list"),
  mapLegend: $("#map-legend"), blueTeamLabel: $("#blue-team-label"), redTeamLabel: $("#red-team-label"),
  replayEmpty: $("#replay-empty"), blueBase: $(".map-base-blue"), redBase: $(".map-base-red"), chartWrap: $("#lead-chart-wrap"), leadLine: $("#lead-line"),
  leadDot: $("#lead-dot"), leadMarkers: $("#lead-markers"), leadValue: $("#lead-value"), leadStartValue: $("#lead-start-value"), leadEndValue: $("#lead-end-value"), caption: $("#replay-caption"),
  controls: $("#replay-controls"), play: $("#play-button"), slider: $("#replay-slider"),
  sliderMarkers: $("#replay-slider-markers"),
  time: $("#time-readout"), timeEnd: $("#time-end"), hasReplayFilter: $("#has-replay-filter"),
  lostFilter: $("#lost-filter"), list: $("#slip-list"), count: $("#slip-count"),
  practiceSummary: $("#practice-summary"), practicePrintNote: $("#practice-print-note"), practiceBaronCounts: $("#practice-baron-counts"),
  practiceSmallSample: $("#practice-small-sample"),
  practiceBaronFilm: $("#practice-baron-film"), practiceSlips: $("#practice-slips"), practiceSlipSummary: $("#practice-slip-summary"),
  practiceDrill: $("#practice-drill"), practiceNote: $("#practice-note"),
  opponentPicker: $("#opponent-picker"), opponentSummary: $("#opponent-summary"), opponentSlips: $("#opponent-slips"),
  proofAnswer: $("#proof-answer"), proofSampleNote: $("#proof-sample-note"),
  proofHeldUp: $("#proof-held-up"), proofHeldUpDetail: $("#proof-held-up-detail"),
  proofHeadcount: $("#proof-headcount"), proofAdjustmentTitle: $("#proof-adjustment-title"),
  proofStrata: $("#proof-strata"), proofStrataNote: $("#proof-strata-note"),
  proofRateAnswer: $("#proof-rate-answer"), proofRateStats: $("#proof-rate-stats"), proofRatePower: $("#proof-rate-power"),
  proofRateHistogram: $("#proof-rate-histogram"), proofRateChart: $("#proof-rate-chart"),
  proofLossAnswer: $("#proof-loss-answer"), proofLossStats: $("#proof-loss-stats"),
  proofLossHistogram: $("#proof-loss-histogram"), proofLossChart: $("#proof-loss-chart"),
  proofKinds: $("#proof-kinds"), proofPractical: $("#proof-practical"),
  proofFairness: $("#proof-fairness"), proofFairnessStats: $("#proof-fairness-stats"),
  proofFairnessHistogram: $("#proof-fairness-histogram"), proofBuckets: $("#proof-buckets"),
};

const state = {
  source: "data", index: null, team: null, detail: null, selectedSlip: null,
  page: "lessons", opponentId: null, currentTime: 0, speed: 4, timer: null, lastTick: 0, detailRequest: 0, opponentRequest: 0, listLimit: 10,
  routeKind: null, routeGameId: null, routeStart: null, kindFilter: "all",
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

function publicTeamName(teamId, suppliedName, fallback = "Unknown team") {
  const teams = state.index?.teams || [];
  const knownName = displayTeamName(teamId, teams);
  if (knownName !== "Unknown team") return knownName;
  const candidate = String(suppliedName || "").trim();
  const knownLabel = teams.find((team) => team.name === candidate)?.name;
  if (knownLabel) return knownLabel;
  if (!candidate || /^\d+$/.test(candidate) || /^team[-_:]/i.test(candidate) || teams.some((team) => String(team.team) === candidate)) return fallback;
  return candidate;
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
  elements.error.textContent = `Team data failed to load. ${error.message}`;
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
  const teamRows = state.index.teams || [];
  state.index.teams = teamRows.map((team) => ({ ...team, name: displayTeamName(team.team, teamRows) }));
  elements.sampleNotice.hidden = !(state.source === "sample" || state.index.invented);
  elements.picker.replaceChildren();
  for (const team of [...(state.index.teams || [])].sort((left, right) => left.name.localeCompare(right.name))) {
    const option = node("option", "", team.name);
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
    const address = addressFor(state.page, elements.picker.value, state.opponentId, {
      kind: state.routeKind,
      gameId: state.routeGameId,
      start: state.routeStart,
    });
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
  state.currentTime = 0;
  state.listLimit = 10;
  applySlipRoute();
  renderOverview();
  renderSlipList(false);
  renderPages();
}

function applySlipRoute() {
  const defaultKind = state.detail?.slips?.some((slip) => slip.frames?.length) ? "has-replay" : "all";
  state.kindFilter = state.routeKind || defaultKind;
  elements.hasReplayFilter.checked = state.kindFilter === "has-replay" || (!state.routeKind && defaultKind === "has-replay");
  elements.lostFilter.checked = false;
  state.selectedSlip = null;
  if (!state.routeGameId || !state.detail) return;
  const source = state.routeKind === "one-down"
    ? state.detail.episodes || []
    : state.routeKind === "baron-down" ? state.detail.baron_film || [] : state.detail.slips || [];
  const index = source.findIndex((slip) =>
    String(slip.game_id) === String(state.routeGameId)
      && (state.routeStart === null || Number(slip.start) === Number(state.routeStart)));
  if (index >= 0) {
    state.selectedSlip = source[index];
    state.currentTime = Number(state.selectedSlip.frames?.[0]?.t) || 0;
    pause();
    state.listLimit = Math.max(state.listLimit, index + 1);
  }
}

async function applyAddress() {
  if (!state.index?.teams?.length) return;
  const route = resolveAddress(window.location.hash, state.index.teams, state.team?.team);
  if (!route.team) return;
  if (window.location.hash !== route.canonical) window.history.replaceState(null, "", route.canonical);
  state.page = route.page;
  state.opponentId = route.opponent?.team ?? null;
  state.routeKind = route.kind;
  state.routeGameId = route.gameId;
  state.routeStart = route.start;
  if (!state.team || String(state.team.team) !== String(route.team.team) || !state.detail) await chooseTeam(route.team.team);
  else {
    applySlipRoute();
    renderSlipList(false);
    renderPages();
  }
}

function renderPages() {
  const pages = {
    lessons: { title: "Lessons", element: elements.lessonsPage, nav: elements.lessonsNav },
    slips: { title: "Slips", element: elements.slipsPage, nav: elements.slipsNav },
    practice: { title: "Film session", element: elements.practicePage, nav: elements.practiceNav },
    opponent: { title: "Next opponent", element: elements.opponentPage, nav: elements.opponentNav },
    proof: { title: "What held up, and what didn't", element: elements.proofPage, nav: elements.proofNav },
    built: { title: "How it was built", element: elements.builtPage, nav: elements.builtNav },
  };
  for (const [name, page] of Object.entries(pages)) {
    const active = name === state.page;
    page.element.hidden = !active;
    if (active) {
      page.nav.setAttribute("aria-current", "page");
      const nav = page.nav.closest("nav");
      const itemBounds = page.nav.getBoundingClientRect();
      const navBounds = nav.getBoundingClientRect();
      if (itemBounds.left < navBounds.left) nav.scrollLeft += itemBounds.left - navBounds.left;
      else if (itemBounds.right > navBounds.right) nav.scrollLeft += itemBounds.right - navBounds.right;
    } else page.nav.removeAttribute("aria-current");
    page.nav.href = addressFor(name, state.team.team, name === "opponent" ? state.opponentId : null);
  }
  elements.pageTitle.textContent = pages[state.page].title;
  elements.pageTitle.classList.toggle("visually-hidden", state.page === "lessons");
  elements.lessonsHeadline.hidden = state.page !== "lessons";
  elements.brandTagline.hidden = state.page !== "lessons";
  const browserPageNames = {
    lessons: "lessons",
    slips: "slips",
    practice: "film session",
    opponent: "next opponent",
    proof: "proof",
    built: "how it was built",
  };
  document.title = `${state.team.name} ${browserPageNames[state.page]} - NoThrow`;
  const projectStats = state.index.project_stats;
  elements.builtStats.textContent = projectStats
    ? `At this build: ${number(projectStats.steps, 0)} documented steps and ${number(projectStats.tests, 0)} automated test cases in the repository.`
    : "Build counts are not included in this data file.";
  elements.picker.value = state.team.team;
  renderLessons();
  renderSlipKindStrip();
  renderPractice();
  renderOpponent().catch(showLoadError);
  renderProof();
  if (state.page === "slips") renderReplay();
}

function renderSlipKindStrip() {
  if (!state.team || !state.index) return;
  elements.slipKindStrip.replaceChildren();
  const activeKind = state.kindFilter === "has-replay" ? "all" : state.kindFilter;
  const leagueOutcomes = state.index.league?.kind_outcomes || {};
  const entries = [
    {
      kind: "one-down",
      name: "Baron, one down",
      count: state.team.episode_summary?.episodes || 0,
      context: "These cases are counted separately from the slips.",
    },
    { kind: "all", name: "All kinds", count: state.team.slips, context: "Choose a kind to see how often teams lost games with that kind of slip." },
  ];
  for (const kind of LESSON_KINDS) {
    const outcome = leagueOutcomes[kind] || {};
    entries.push({
      kind,
      name: slipKindLabel(kind),
      count: state.team.kinds?.[kind] || 0,
      lossShare: outcome.loss_share,
      context: `In all leagues, teams lost ${rateText(outcome.loss_share)} of the games with this kind of slip.`,
    });
  }
  for (const item of entries) {
    const button = node("button", "slip-kind-filter");
    button.type = "button";
    button.dataset.kind = item.kind;
    button.setAttribute("aria-pressed", String(activeKind === item.kind));
    button.title = item.kind === "all" ? "Show every kind of slip" : item.context;
    button.append(node("strong", "", item.name), node("span", "", number(item.count, 0)));
    button.addEventListener("click", () => {
      state.kindFilter = item.kind;
      state.listLimit = 10;
      renderSlipList();
      renderSlipKindStrip();
    });
    elements.slipKindStrip.append(button);
  }
  const activeContext = entries.find((item) => item.kind === activeKind)?.context || "";
  elements.slipKindContext.textContent = [entries[0].context, activeContext === entries[0].context ? "" : activeContext]
    .filter(Boolean)
    .join(" ");
}

function proofPercent(value) {
  return value === null || value === undefined ? "No estimate" : `${number(Number(value) * 100, 0)}%`;
}

function proofDecision(question) {
  if (!question || question.p === null || question.p === undefined) return "Not shown";
  return Number(question.p) < 0.05 ? "Yes" : "Not clear in these splits";
}

function proofSplitRange(sensitivity) {
  const lowValue = sensitivity?.middle_95?.low;
  const highValue = sensitivity?.middle_95?.high;
  if (lowValue === null || lowValue === undefined || highValue === null || highValue === undefined) {
    return "The middle 95% range cannot be estimated from these splits.";
  }
  const low = Number(lowValue);
  const high = Number(highValue);
  if (!Number.isFinite(low) || !Number.isFinite(high)) return "The middle 95% range cannot be estimated from these splits.";
  return `Middle 95% of split results: ${low.toFixed(2)} to ${high.toFixed(2)}. This shows how much the answer moves with the split; it is not a confidence interval.`;
}

function proofCorrelationAnswer(sensitivity, splitCount, subject) {
  if (sensitivity?.average === null || sensitivity?.average === undefined) return `There is no estimate for ${subject} in these splits.`;
  const average = Number(sensitivity?.average);
  if (!Number.isFinite(average)) return `There is no estimate for ${subject} in these splits.`;
  const lowValue = sensitivity?.middle_95?.low;
  const highValue = sensitivity?.middle_95?.high;
  if (lowValue === null || lowValue === undefined || highValue === null || highValue === undefined) {
    return `The link for ${subject} averaged ${average.toFixed(2)}, but its split range has no estimate.`;
  }
  const low = Number(lowValue);
  const high = Number(highValue);
  if (!Number.isFinite(low) || !Number.isFinite(high)) {
    return `The link for ${subject} averaged ${average.toFixed(2)}, but its split range has no estimate.`;
  }
  const splits = number(splitCount, 0);
  if (low <= 0 && high >= 0) {
    return `Not from this data. The middle 95% of split results includes zero (${low.toFixed(2)} to ${high.toFixed(2)}); the link for ${subject} averaged ${average.toFixed(2)} across ${splits} splits.`;
  }
  return `Held up in part. The link for ${subject} averaged ${average.toFixed(2)} across ${splits} splits, with the middle 95% from ${low.toFixed(2)} to ${high.toFixed(2)}.`;
}

function proofRangeLabel(sensitivity, heldLabel = "Held up in part") {
  const low = sensitivity?.middle_95?.low;
  const high = sensitivity?.middle_95?.high;
  if (low === null || low === undefined || high === null || high === undefined) return "Not enough split results";
  const lower = Number(low);
  const upper = Number(high);
  if (!Number.isFinite(lower) || !Number.isFinite(upper)) return "Not enough split results";
  return lower > 0 ? heldLabel : "Did not hold up";
}

function proofKindName(kind) {
  return slipKindLabel(kind);
}

function rateText(value) {
  return `${Math.round((Number(value) || 0) * 100)}%`;
}

const LESSON_KINDS = ["fight", "caught-objective", "objective", "caught", "map"];

function renderBaronPicture(headcounts) {
  elements.lessonBaronPicture.replaceChildren();
  const panels = [
    { key: "5v5", title: "All ten alive", rate: "opponent_rate", count: "opponent_takes", barons: "opponent_barons", otherRate: "leader_rate", otherCount: "leader_takes", otherLabel: "You take it", meaning: "They take Baron" },
    { key: "4v5", title: "One of yours is dead", rate: "opponent_rate", count: "opponent_takes", barons: "opponent_barons", otherRate: "leader_rate", otherCount: "leader_takes", otherLabel: "You take it", meaning: "They take Baron" },
    { key: "5v4", title: "One of theirs is dead", rate: "leader_rate", count: "leader_takes", barons: "leader_barons", otherRate: "opponent_rate", otherCount: "opponent_takes", otherLabel: "They take it", meaning: "You take Baron" },
  ];
  for (const panel of panels) {
    const { key } = panel;
    const item = headcounts[key] || {};
    const [forAlive, againstAlive] = key.split("v").map(Number);
    const card = node("article", "baron-headcount-panel");
    const marks = node("div", "baron-headcount-marks");
    marks.setAttribute("role", "img");
    marks.setAttribute("aria-label", `${forAlive} of your players alive and ${againstAlive} opponents alive`);
    for (const [label, alive, side] of [["Your team", forAlive, "yours"], ["Their team", againstAlive, "theirs"]]) {
      const row = node("div", "baron-mark-row");
      row.setAttribute("aria-hidden", "true");
      row.dataset.team = label;
      for (let index = 0; index < 5; index += 1) {
        row.append(node("span", `baron-player-mark ${side}${index < alive ? "" : " is-dead"}`));
      }
      marks.append(row);
    }
    card.append(
      marks,
      node("h2", "baron-headcount-title", panel.title),
      node("strong", `baron-headcount-number ${panel.meaning === "You take Baron" ? "you-take" : "they-take"}`, rateText(item[panel.rate])),
      node("span", "baron-headcount-meaning", panel.meaning),
      node("p", "baron-headcount-detail", `${number(item[panel.count], 0)} of ${number(item.moments, 0)} moments`),
      node("p", "baron-headcount-barons", `${number(item[panel.barons], 0)} different Barons: one Baron can be counted at more than one moment.`),
      node("p", `baron-headcount-complement ${panel.otherLabel === "You take it" ? "you-take" : "they-take"}`, `${panel.otherLabel}: ${rateText(item[panel.otherRate])} (${number(item[panel.otherCount], 0)} of ${number(item.moments, 0)})`),
    );
    if (Number(item.moments) < 30) {
      card.append(node("small", "small-sample", "Small sample."));
    }
    elements.lessonBaronPicture.append(card);
  }
}

function renderEpisodePicture(groups) {
  elements.lessonEpisodePicture.replaceChildren();
  const panels = [
    { key: "second", title: "You lose a second player", yours: 3, theirs: 5 },
    { key: "alone", title: "Nobody else dies", yours: 4, theirs: 5 },
    { key: "traded", title: "You trade one back", yours: 4, theirs: 4 },
  ];
  for (const panel of panels) {
    const item = groups[panel.key] || {};
    const episodes = Number(item.episodes) || 0;
    const takes = Number(item.opponent_takes) || 0;
    const card = node("article", "baron-headcount-panel episode-panel");
    const marks = node("div", "baron-headcount-marks");
    marks.setAttribute("role", "img");
    marks.setAttribute("aria-label", `${panel.yours} of your players alive and ${panel.theirs} opponents alive`);
    for (const [label, alive, side] of [["Your team", panel.yours, "yours"], ["Their team", panel.theirs, "theirs"]]) {
      const row = node("div", "baron-mark-row");
      row.setAttribute("aria-hidden", "true");
      row.dataset.team = label;
      for (let index = 0; index < 5; index += 1) {
        row.append(node("span", `baron-player-mark ${side}${index < alive ? "" : " is-dead"}`));
      }
      marks.append(row);
    }
    card.append(
      marks,
      node("h2", "baron-headcount-title", panel.title),
      node("strong", "baron-headcount-number they-take", rateText(episodes ? takes / episodes : 0)),
      node("span", "baron-headcount-meaning", "They take Baron"),
      node("p", "baron-headcount-detail", `${number(takes, 0)} of ${number(episodes, 0)}`),
    );
    card.append(node("p", "baron-headcount-complement", episodeTakeLine(item, "leader", "You take it:")));
    elements.lessonEpisodePicture.append(card);
  }
}

function renderLessons() {
  if (!state.index || !state.team) return;
  const lessons = state.index.lessons || {};
  const baron = lessons.baron || {};
  const headcounts = baron.headcounts || {};
  const episodes = lessons.episodes || {};
  const summary = episodes.summary || {};
  const groups = episodes.by_group || {};
  elements.lessonsHeadline.textContent = "One down with Baron up? Don't lose another.";
  renderEpisodePicture(groups);
  elements.lessonScope.textContent = `Groups are fixed 20 seconds after the first death; Barons counted in the 60 seconds after that. ${number(summary.episodes, 0)} cases in ${number(summary.games, 0)} matches. These counts show a link, not proof of cause.${state.index.invented ? " NoThrow invented sample data." : ""}`;
  const second = groups.second || {};
  const noSecond = [groups.alone || {}, groups.traded || {}];
  const noSecondEpisodes = noSecond.reduce((total, item) => total + (Number(item.episodes) || 0), 0);
  const noSecondTakes = noSecond.reduce((total, item) => total + (Number(item.opponent_takes) || 0), 0);
  const adjusted = episodes.adjusted || {};
  const adjustedRange = adjusted.lower === null || adjusted.lower === undefined || adjusted.upper === null || adjusted.upper === undefined
    ? "range not estimated from these cases"
    : `likely range ${Number(adjusted.lower).toFixed(1)} to ${Number(adjusted.upper).toFixed(1)}`;
  elements.lessonEpisodeSummary.textContent = `Without a second death (the last two cards together) they took it in ${number(noSecondTakes, 0)} of ${number(noSecondEpisodes, 0)} cases, ${rateText(noSecondEpisodes ? noSecondTakes / noSecondEpisodes : 0)}. At the same time and lead, a second death goes with losing Baron ${adjusted.ratio === null || adjusted.ratio === undefined ? "at a rate not estimated from these cases" : `${Number(adjusted.ratio).toFixed(1)} times as often`} (${adjustedRange}).`;
  elements.lessonEpisodeNote.textContent = `In ${number(second.opponent_lost_too, 0)} of the ${number(second.episodes, 0)} the opponent had lost someone too.`;
  renderBaronPicture(headcounts);
  elements.lessonHeadcountScope.textContent = "Barons counted in the 90 seconds after each recorded headcount while ahead by 2,000 or more; counts are not unique matches.";
  elements.lessonFilmAction.replaceChildren();
  const secondDeaths = state.team.episode_summary?.by_group?.second || {};
  const action = episodeFilmAction(state.team.name, secondDeaths);
  const firstEpisode = orderedEpisodeCases(state.detail?.episodes || []).find((episode) => episode.frames?.length);
  const link = node("a", "button-secondary", action.text);
  link.href = addressFor("slips", state.team.team, null, {
    kind: "one-down",
    gameId: firstEpisode?.game_id,
    start: firstEpisode?.start,
  });
  elements.lessonFilmAction.append(link);
  if (action.smallSample) elements.lessonFilmAction.append(node("small", "small-sample", "Small sample."));

  elements.lessonTimeTable.replaceChildren();
  const bandNames = {
    "before 25": "Before 25:00",
    "25 to 30": "25:00 to 30:00",
    "30 on": "After 30:00",
    "2,000-3,999": "2,000 to 3,999 ahead",
    "4,000-6,999": "4,000 to 6,999 ahead",
    "7,000 on": "7,000 or more ahead",
  };
  for (const cellData of episodes.comparison_marginals || []) {
    const row = node("tr");
    row.append(node("th", "", bandNames[cellData.band] || cellData.band));
    for (const key of ["second", "no_second"]) {
      const item = cellData[key] || {};
      row.append(node("td", "", `${rateText(item.opponent_rate)} · ${number(item.opponent_takes, 0)} of ${number(item.episodes, 0)}`));
    }
    elements.lessonTimeTable.append(row);
  }
  const ratioAvailable = adjusted.ratio !== null && adjusted.ratio !== undefined;
  const rangeText = adjusted.lower === null || adjusted.lower === undefined || adjusted.upper === null || adjusted.upper === undefined
    ? "no range estimate"
    : `likely range ${Number(adjusted.lower).toFixed(1)} to ${Number(adjusted.upper).toFixed(1)}`;
  elements.lessonTimeSentence.textContent = ratioAvailable
    ? `At the same time and lead, a second death goes with losing Baron ${Number(adjusted.ratio).toFixed(1)} times as often (${rangeText}).`
    : "At the same time and lead, these cases do not give a stable adjusted ratio.";

  const leadCells = new Map((lessons.lead_slips || []).map((item) => [`${item.time}|${item.lead}`, item]));
  const leadTimes = [["12-20", "12:00 to 20:00"], ["20-25", "20:00 to 25:00"], ["25-30", "25:00 to 30:00"], ["30+", "After 30:00"]];
  const leadBands = ["2,000-2,999", "3,000-4,999", "5,000-7,999", "8,000+"];
  elements.lessonSlipTable.replaceChildren();
  for (const [time, label] of leadTimes) {
    const row = node("tr");
    row.append(node("th", "", label));
    for (const lead of leadBands) {
      const cell = leadCells.get(`${time}|${lead}`) || {};
      const observations = Number(cell.observations) || 0;
      const text = observations
        ? `${rateText(cell.slip_chance)} · ${number(cell.slips, 0)} of ${number(observations, 0)} moments`
        : "—";
      row.append(node("td", "", text));
    }
    elements.lessonSlipTable.append(row);
  }
  elements.lessonSlipSentence.textContent = "Each cell shows slips in observed 30-second moments at that game time and lead; moments are counted separately.";
}

function renderProofScatter(container, question, title) {
  container.replaceChildren();
  const points = question?.points || [];
  if (!points.length) {
    container.append(node("p", "proof-note", "Not enough eligible teams to draw this chart."));
    return;
  }
  const width = 360;
  const height = 220;
  const left = 50;
  const top = 12;
  const plotWidth = 286;
  const plotHeight = 158;
  const share = title === "Share of led games lost";
  const maximumValue = Math.max(0, ...points.flatMap((point) => [Number(point.earlier) || 0, Number(point.later) || 0])) || 1;
  const maximum = share ? maximumValue * 1.05 : maximumValue;
  const svg = svgElement("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "proof-scatter",
    role: "img",
    "aria-label": `${title}: earlier half across, later half up. Numbers are ${share ? "shares from zero to one" : "slips per 10 lead minutes"}. The picked team is circled.`,
  });
  const axis = svgElement("path", {
    d: `M ${left} ${top} V ${top + plotHeight} H ${left + plotWidth}`,
    class: "proof-axis",
  });
  svg.append(axis);
  const xLabel = svgElement("text", { x: left + plotWidth / 2, y: 217, class: "proof-axis-label", "text-anchor": "middle" });
  xLabel.textContent = share ? "Early loss share" : "Early slip rate";
  const yLabel = svgElement("text", {
    x: 12,
    y: top + plotHeight / 2,
    class: "proof-axis-label",
    "text-anchor": "middle",
    transform: `rotate(-90 12 ${top + plotHeight / 2})`,
  });
  yLabel.textContent = share ? "Late loss share" : "Late slip rate";
  svg.append(xLabel, yLabel);
  for (const fraction of [0, 0.5, 1]) {
    const tickValue = maximumValue * fraction;
    const tickPosition = tickValue / maximum;
    const label = share ? `${Math.round(tickValue * 100)}%` : number(tickValue, 1);
    const xTick = svgElement("text", {
      x: left + plotWidth * tickPosition,
      y: top + plotHeight + 15,
      class: "proof-tick",
      "text-anchor": fraction === 0 ? "start" : fraction === 1 ? "end" : "middle",
    });
    xTick.textContent = label;
    const yTick = svgElement("text", {
      x: left - 8,
      y: top + plotHeight * (1 - tickPosition) + 3,
      class: "proof-tick",
      "text-anchor": "end",
    });
    yTick.textContent = label;
    svg.append(xTick, yTick);
  }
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
  container.append(svg, node("p", "proof-note", "Date-ordered split; the picked team is circled when it is in this test."));
}

function renderProofHistogram(container, sensitivity, title) {
  container.replaceChildren();
  const values = (sensitivity?.correlations || []).filter((value) => typeof value === "number" && Number.isFinite(value));
  if (!values.length) {
    container.append(node("p", "proof-note", "Not enough eligible teams for a split histogram."));
    return;
  }
  const bins = Array(20).fill(0);
  for (const value of values) {
    const index = Math.max(0, Math.min(bins.length - 1, Math.floor((Number(value) + 1) * bins.length / 2)));
    bins[index] += 1;
  }
  const width = 340;
  const height = 126;
  const left = 24;
  const top = 8;
  const plotWidth = 300;
  const plotHeight = 82;
  const maximum = Math.max(1, ...bins);
  const svg = svgElement("svg", {
    viewBox: `0 0 ${width} ${height}`,
    class: "proof-histogram",
    role: "img",
    "aria-label": `${title}: histogram of ${number(values.length, 0)} random-split correlations, with a vertical reference line at zero.`,
  });
  const barWidth = plotWidth / bins.length;
  bins.forEach((count, index) => {
    const barHeight = count / maximum * plotHeight;
    svg.append(svgElement("rect", {
      x: left + index * barWidth + 1,
      y: top + plotHeight - barHeight,
      width: Math.max(1, barWidth - 2),
      height: barHeight,
      class: "proof-histogram-bar",
    }));
  });
  svg.append(svgElement("path", {
    d: `M ${left} ${top + plotHeight} H ${left + plotWidth}`,
    class: "proof-axis",
  }));
  svg.append(svgElement("path", {
    d: `M ${left + plotWidth / 2} ${top} V ${top + plotHeight}`,
    class: "proof-zero-line",
  }));
  for (const [label, fraction] of [["-1", 0], ["0", 0.5], ["1", 1]]) {
    const tick = svgElement("text", {
      x: left + plotWidth * fraction,
      y: top + plotHeight + 16,
      class: "proof-tick",
      "text-anchor": fraction === 0 ? "start" : fraction === 1 ? "end" : "middle",
    });
    tick.textContent = label;
    svg.append(tick);
  }
  container.append(svg, node("p", "proof-note", `${number(values.length, 0)} valid results. Vertical line marks zero correlation.`));
}

function renderProof() {
  if (!state.index || !state.team) return;
  const proof = state.index.proof || {};
  const lessonEpisodes = state.index.lessons?.episodes || {};
  const lessonGroups = lessonEpisodes.by_group || {};
  const second = lessonGroups.second || {};
  const noSecondGroups = [lessonGroups.alone || {}, lessonGroups.traded || {}];
  const noSecondCases = noSecondGroups.reduce((total, item) => total + (Number(item.episodes) || 0), 0);
  const noSecondTakes = noSecondGroups.reduce((total, item) => total + (Number(item.opponent_takes) || 0), 0);
  const teamCount = Number(proof.eligible_teams) || 0;
  const sensitivity = proof.split_sensitivity || {};
  const splitCount = Number(sensitivity.count) || 0;
  const teamRule = `The same eligibility rule applies in every split: at least ${number(proof.minimum_led_games, 0)} led games overall and ${number(proof.minimum_half_led_games, 0)} in each half.`;
  const adjustedEpisode = lessonEpisodes.adjusted || {};
  const adjustedEpisodeRange = adjustedEpisode.lower === null || adjustedEpisode.lower === undefined
    || adjustedEpisode.upper === null || adjustedEpisode.upper === undefined
    ? "range not estimated"
    : `likely range ${Number(adjustedEpisode.lower).toFixed(1)} to ${Number(adjustedEpisode.upper).toFixed(1)}`;
  const adjustedHeadcount = state.index.lessons?.baron?.adjusted || {};
  const overallRatioValue = adjustedHeadcount.ratio;
  const overallRatio = Number(overallRatioValue);
  const overallRatioAvailable = overallRatioValue !== null && overallRatioValue !== undefined && Number.isFinite(overallRatio);
  const rateLabel = proofRangeLabel(sensitivity.rate);
  const seasonEntries = Object.entries(lessonEpisodes.by_season || {})
    .sort(([left], [right]) => Number(left) - Number(right));
  const seasonResults = seasonEntries.map(([season, item]) => {
    const seasonSecond = item.by_group?.second || {};
    const seasonNoSecond = [item.by_group?.alone || {}, item.by_group?.traded || {}];
    const noSecondCasesForSeason = seasonNoSecond.reduce((total, group) => total + (Number(group.episodes) || 0), 0);
    const noSecondTakesForSeason = seasonNoSecond.reduce((total, group) => total + (Number(group.opponent_takes) || 0), 0);
    const adjusted = item.adjusted || {};
    const range = adjusted.lower === null || adjusted.lower === undefined || adjusted.upper === null || adjusted.upper === undefined
      ? "range not estimated"
      : `likely range ${Number(adjusted.lower).toFixed(1)} to ${Number(adjusted.upper).toFixed(1)}`;
    const ratio = adjusted.ratio === null || adjusted.ratio === undefined ? "adjusted ratio not estimated" : `${Number(adjusted.ratio).toFixed(1)} times as often`;
    return `${season}: second death ${number(seasonSecond.opponent_takes, 0)} of ${number(seasonSecond.episodes, 0)}; no second death ${number(noSecondTakesForSeason, 0)} of ${number(noSecondCasesForSeason, 0)}; ${ratio} (${range})`;
  });
  const lossLow = sensitivity.led_loss?.middle_95?.low;
  const lossHigh = sensitivity.led_loss?.middle_95?.high;
  const lossRangeAvailable = lossLow !== null && lossLow !== undefined && lossHigh !== null && lossHigh !== undefined
    && Number.isFinite(Number(lossLow)) && Number.isFinite(Number(lossHigh));
  const lossHeld = lossRangeAvailable && Number(lossLow) > 0;
  const rateNotHeld = rateLabel === "Did not hold up";
  const rateNoEstimate = rateLabel === "Not enough split results";
  const kindTested = (proof.kinds || []).some((item) => item.p !== null && item.p !== undefined);
  const kindHeld = (proof.kinds || []).some((item) => item.p !== null && item.p !== undefined && Number(item.p) < 0.05);
  elements.proofAnswer.textContent = [
    `Second death: They took Baron in ${number(second.opponent_takes, 0)} of ${number(second.episodes, 0)} cases (${rateText(second.episodes ? second.opponent_takes / second.episodes : 0)}), versus ${number(noSecondTakes, 0)} of ${number(noSecondCases, 0)} without a second death (${rateText(noSecondCases ? noSecondTakes / noSecondCases : 0)}).`,
    adjustedEpisode.ratio === null || adjustedEpisode.ratio === undefined
      ? "Adjusted for time and lead: the sample is too small for a stable ratio."
      : `Adjusted for time and lead: ${Number(adjustedEpisode.ratio).toFixed(1)} times as often (${adjustedEpisodeRange}).`,
    seasonResults.length ? `Each season on its own: ${seasonResults.join("; ")}.` : "There are no season-by-season episode cases to show.",
    lossHeld
      ? "Held up in part: teams that lost more leads in one half of their matches did so in the other half too. Most of that is team strength."
      : lossRangeAvailable
        ? "Did not hold up: teams that lost more leads in one half did not reliably do so in the other half."
        : "There are too few eligible teams to compare lost leads across halves.",
    rateNotHeld && kindTested && !kindHeld
      ? "Did not hold up: how often a team lets leads slip, and how. It did not carry over."
      : rateNoEstimate && !kindTested
        ? "There are too few eligible teams to compare slip frequency or kind across halves."
        : rateNoEstimate && !kindHeld
          ? "There are too few eligible teams to compare slip frequency across halves."
        : rateNotHeld && !kindTested && !kindHeld
            ? "Slip frequency did not carry over; the kinds were not tested."
            : "Mixed result: some slip measures carried over in these checks; see the results below.",
  ].join("\n");
  elements.proofSampleNote.textContent = teamCount
    ? `${number(teamCount, 0)} teams qualify in the date split. ${teamRule} The dots show the date split; the histograms show random splits.`
    : `There are not enough teams with led games in both halves. ${teamRule}`;
  elements.proofHeldUp.textContent = `They took Baron in ${number(second.opponent_takes, 0)} of ${number(second.episodes, 0)} cases with a second death (${rateText(second.episodes ? second.opponent_takes / second.episodes : 0)}), versus ${number(noSecondTakes, 0)} of ${number(noSecondCases, 0)} cases without a second death (${rateText(noSecondCases ? noSecondTakes / noSecondCases : 0)}).`;
  elements.proofHeldUpDetail.textContent = `${adjustedEpisode.ratio === null || adjustedEpisode.ratio === undefined ? "Adjusted for time and lead: no stable ratio from this sample." : `Adjusted for time and lead: ${Number(adjustedEpisode.ratio).toFixed(1)} times as often (${adjustedEpisodeRange}).`} ${seasonResults.length ? `By season: ${seasonResults.join("; ")}.` : "No season-specific episode counts in this sample."}`;
  const fiveVFive = state.index.lessons?.baron?.headcounts?.["5v5"] || {};
  const fourVFive = state.index.lessons?.baron?.headcounts?.["4v5"] || {};
  elements.proofHeadcount.textContent = `Head count, a smaller lesson: at 4v5, they took Baron in ${number(fourVFive.opponent_takes, 0)} of ${number(fourVFive.moments, 0)} moments; at 5v5, ${number(fiveVFive.opponent_takes, 0)} of ${number(fiveVFive.moments, 0)}. Adjusted for time and lead, ${overallRatioAvailable ? `${overallRatio.toFixed(1)} times as often (${adjustedHeadcount.lower === null || adjustedHeadcount.lower === undefined || adjustedHeadcount.upper === null || adjustedHeadcount.upper === undefined ? "range not estimated" : `likely range ${Number(adjustedHeadcount.lower).toFixed(1)} to ${Number(adjustedHeadcount.upper).toFixed(1)}`})` : "there is no stable ratio in this sample"}.`;
  elements.proofStrata.replaceChildren();
  for (const cellData of lessonEpisodes.comparison_cells || []) {
    const row = node("tr");
    row.append(
      node("th", "", `${cellData.time_band} · ${cellData.lead_band}`),
      node("td", "", `${number(cellData.second?.opponent_takes, 0)} of ${number(cellData.second?.episodes, 0)}`),
      node("td", "", `${number(cellData.no_second?.opponent_takes, 0)} of ${number(cellData.no_second?.episodes, 0)}`),
    );
    elements.proofStrata.append(row);
  }
  elements.proofAdjustmentTitle.textContent = adjustedEpisode.ratio === null || adjustedEpisode.ratio === undefined
    ? "How the adjusted comparison is worked out"
    : `How the ${Number(adjustedEpisode.ratio).toFixed(1)} is worked out`;
  elements.proofStrataNote.textContent = "A Mantel–Haenszel ratio compares second-death and no-second-death cases within each time-and-lead group, then combines those group comparisons.";
  elements.proofRateAnswer.textContent = proofCorrelationAnswer(sensitivity.rate, splitCount, "slip rates");
  elements.proofRateStats.textContent = proofSplitRange(sensitivity.rate);
  const power = proof.slip_rate_power || {};
  elements.proofRatePower.textContent = power.available
    ? `Teams differ by only about ${Math.round(Number(power.coefficient_variation) * 100)}% once luck is removed, and a typical team has about ${Math.round(Number(power.typical_slips_per_half))} slips in each half. Even a real difference that size would show a link of only about ${Number(power.average_correlation).toFixed(1)}.`
    : "Not enough eligible teams to estimate how much slip rates differ beyond luck.";
  elements.proofLossAnswer.textContent = proofLedLossAnswer(sensitivity.led_loss);
  elements.proofLossStats.textContent = proofSplitRange(sensitivity.led_loss);
  renderProofScatter(elements.proofRateChart, proof.rate, "Slip rate");
  renderProofScatter(elements.proofLossChart, proof.led_loss, "Share of led games lost");
  renderProofHistogram(elements.proofRateHistogram, sensitivity.rate, "Slip rate");
  renderProofHistogram(elements.proofLossHistogram, sensitivity.led_loss, "Led-game loss share");

  elements.proofKinds.replaceChildren();
  for (const item of proof.kinds || []) {
    const decision = proofDecision(item);
    const row = node("tr");
    row.append(
      node("th", "", proofKindName(item.kind)),
      node("td", "", decision === "Yes" ? "Held up" : decision === "Not shown" ? "Not tested" : "Did not carry over"),
      node("td", "", Number.isFinite(Number(item.correlation)) ? Number(item.correlation).toFixed(2) : "—"),
      node("td", "", item.p === null || item.p === undefined ? "—" : Number(item.p).toFixed(3)),
    );
    elements.proofKinds.append(row);
  }

  const practical = proof.practical;
  if (!practical?.available) {
    elements.proofPractical.textContent = "There are not enough eligible teams to compare the highest-rate third with the lowest-rate third.";
  } else {
    const describe = (label, group) => `${label} (${number(group.team_count, 0)} teams) lost ${number(group.led_lost, 0)} of ${number(group.games_led, 0)} led games (${proofPercent(group.share)}).`;
    elements.proofPractical.textContent = `This mostly reflects team strength: stronger teams can both have fewer slips and lose fewer led games, so this is not evidence that reducing slips caused the difference. ${describe("Highest earlier slip-rate third", practical.high)} ${describe("Lowest earlier slip-rate third", practical.low)}`;
  }

  elements.proofFairness.textContent = proofCorrelationAnswer(sensitivity.fairness, splitCount, "strength-adjusted led-game loss");
  elements.proofFairnessStats.textContent = proofSplitRange(sensitivity.fairness);
  renderProofHistogram(elements.proofFairnessHistogram, sensitivity.fairness, "Strength-adjusted led-game loss share");

  elements.proofBuckets.replaceChildren();
  for (const item of proof.slip_buckets || []) {
    const row = node("div", "proof-bucket");
    const won = item.share_won === null ? "No led games in this group." : `${number(item.won, 0)} of ${number(item.games, 0)} won (${proofPercent(item.share_won)}).`;
    row.append(node("strong", "", `${item.bucket} ${item.bucket === "1" ? "slip" : "slips"}`), node("span", "", won));
    elements.proofBuckets.append(row);
  }
}

function renderPractice() {
  if (!state.detail || !state.team) return;
  elements.practiceSummary.textContent = state.team.name;
  elements.practiceBaronCounts.replaceChildren();
  elements.practiceSmallSample.hidden = true;
  const teamGroups = state.team.episode_summary?.by_group || {};
  const allGroups = state.index.lessons?.episodes?.by_group || {};
  const groupLabels = { second: "You lose a second player", alone: "Nobody else dies", traded: "You trade one back" };
  let hasSmallGroup = false;
  for (const key of ["second", "alone", "traded"]) {
    const own = teamGroups[key] || {};
    const all = allGroups[key] || {};
    const card = node("article", "practice-episode-group");
    card.append(node("h3", "", groupLabels[key]));
    episodeOutcomeLines(own, all).forEach((text, index) => {
      const tone = index === 1 ? "you-take" : "they-take";
      card.append(node("p", `practice-episode-counts ${tone}`, text));
    });
    hasSmallGroup ||= Number(own.episodes) < 30;
    elements.practiceBaronCounts.append(card);
  }
  if (hasSmallGroup) {
    elements.practiceSmallSample.textContent = "Small sample: read the film, not the numbers";
    elements.practiceSmallSample.hidden = false;
  }

  elements.practiceBaronFilm.replaceChildren();
  const film = state.detail.episodes || [];
  const replayFilm = prioritizedEpisodeReplays(film);
  if (!film.length) {
    elements.practiceBaronFilm.append(node("p", "", "No one-down episodes are available to review."));
  } else {
    for (const item of replayFilm) {
      const gameNumber = item.game === null || item.game === undefined ? "?" : number(item.game, 0);
      const group = item.group === "second" ? "A second one dies" : item.group === "traded" ? "You trade one back" : "Nobody else dies";
      const opponentName = publicTeamName(item.opponent, item.opponent_name, "another team");
      const label = `${item.date || "Date not recorded"} · Game ${gameNumber} vs ${opponentName} · ${group}`;
      const link = node("a", "practice-example-link");
      link.href = addressFor("slips", state.team.team, null, { kind: "one-down", gameId: item.game_id, start: item.start });
      link.append(node("strong", "", label), node("span", "", episodeDetails(item)), node("span", "", "Watch replay"));
      elements.practiceBaronFilm.append(link);
    }
    const withoutReplay = film.filter((item) => !item.frames?.length).length;
    if (withoutReplay) elements.practiceBaronFilm.append(node("p", "practice-film-dates", `${number(withoutReplay, 0)} more without a replay in this demo.`));
  }

  elements.practiceSlips.replaceChildren();
  const kindCounts = state.team.kinds || {};
  const [mostCommonKind, mostCommonCount] = Object.entries(kindCounts).sort((left, right) => Number(right[1]) - Number(left[1]))[0] || [null, 0];
  const mostCommonLabel = mostCommonKind ? slipKindLabel(mostCommonKind).replace(/^./, (letter) => letter.toLowerCase()) : "no slip kind";
  elements.practiceSlipSummary.textContent = `What happened most in your slips: ${mostCommonLabel}, ${number(mostCommonCount, 0)} of ${number(state.team.slips, 0)}.`;
  const slips = [...(state.detail.slips || [])]
    .sort((left, right) => (Number(right.lost) || 0) - (Number(left.lost) || 0))
    .slice(0, 3);
  const replaySlips = slips.filter((slip) => slip.frames?.length);
  if (!slips.length) {
    elements.practiceSlips.append(node("p", "", "No slips are available to review."));
  } else {
    for (const slip of replaySlips) {
      const link = node("a", "practice-example-link");
      link.href = addressFor("slips", state.team.team, null, { kind: slip.kind, gameId: slip.game_id, start: slip.start });
      link.append(
        node("strong", "", `${slip.date || "Date not recorded"} · Game ${slip.game ?? "?"} vs ${publicTeamName(slip.opponent_id, slip.opponent, "another team")} · ${formatTime(slip.start)}`),
        node("span", "", slip.text || detailsFor(slip)),
      );
      elements.practiceSlips.append(link);
    }
    const shownDates = new Set(replaySlips.map((slip) => slip.date || "Date not recorded"));
    const dates = [...new Set(slips.filter((slip) => !slip.frames?.length).map((slip) => slip.date || "Date not recorded"))]
      .filter((date) => !shownDates.has(date));
    if (dates.length) elements.practiceSlips.append(node("p", "practice-film-dates", `Other dates: ${dates.join(", ")}.`));
    if (!replaySlips.length && !dates.length) elements.practiceSlips.append(node("p", "", "No slip replay is available."));
  }

  elements.practiceDrill.replaceChildren(node("h2", "", "Practice drill"));
  for (const [label, text] of [
    ["Setup", "you are 3,000 ahead at 28:00, Baron is up, one of yours just died."],
    ["Goal", "for 20 seconds nobody else dies. Trade one back or leave."],
    ["Score", "a point if no second player dies, two if you also trade one back."],
  ]) {
    const line = node("p", "drill-line");
    line.append(node("strong", "", `${label}: `), document.createTextNode(text));
    elements.practiceDrill.append(line);
  }
  elements.practiceNote.textContent = "This is film review, not a forecast.";
}

async function renderOpponent() {
  if (!state.team || !state.index) return;
  const opponents = (state.index.teams || []).filter((team) => String(team.team) !== String(state.team.team));
  const opponent = opponents.find((team) => String(team.team) === String(state.opponentId))
    || recentOpponent(opponents, state.detail?.slips);
  state.opponentId = opponent?.team ?? null;
  elements.opponentNav.href = addressFor("opponent", state.team.team, state.opponentId);
  elements.opponentPicker.replaceChildren();
  for (const team of opponents) {
    const option = node("option", "", team.name);
    option.value = team.team;
    elements.opponentPicker.append(option);
  }
  elements.opponentPicker.disabled = !opponent;
  elements.opponentPicker.value = opponent?.team ?? "";
  elements.opponentSlips.replaceChildren();
  if (!opponent) {
    elements.opponentSummary.textContent = "There is no other team available to compare.";
    return;
  }
  elements.opponentSummary.textContent = opponentSentence(opponent, state.index.league || {});
  const request = ++state.opponentRequest;
  const file = opponent.file || `team-${encodeURIComponent(opponent.team)}.json`;
  elements.opponentSlips.append(node("p", "opponent-loading", `Loading ${opponent.name}'s film...`));
  const detail = await getJson(`${state.source}/${file}`);
  if (!isLatestRequest(request, state.opponentRequest) || String(state.opponentId) !== String(opponent.team)) return;
  elements.opponentSlips.replaceChildren();
  const episodes = replayFirstSlips(detail.episodes || []).slice(0, 3);
  if (episodes.length) {
    elements.opponentSlips.append(node("h3", "opponent-slip-heading", "One down, Baron up"));
    for (const episode of episodes) {
      const gameNumber = episode.game === null || episode.game === undefined ? "?" : number(episode.game, 0);
      const matchOpponent = publicTeamName(episode.opponent, episode.opponent_name, "the other team");
      const label = `${episode.date || "Date not recorded"} · Game ${gameNumber} vs ${matchOpponent}`;
      const sentence = episodeOpponentSentence({
        ...episode,
        team_name: publicTeamName(episode.team, episode.team_name, opponent.name),
        opponent_name: publicTeamName(episode.opponent, episode.opponent_name, "the other team"),
      });
      if (episode.frames?.length) {
        const link = node("a", "opponent-slip-link");
        link.href = addressFor("slips", opponent.team, null, { kind: "one-down", gameId: episode.game_id, start: episode.start });
        link.append(node("strong", "", label), node("span", "", sentence), node("span", "opponent-watch-action", "Watch replay"));
        elements.opponentSlips.append(link);
      } else {
        const item = node("div", "opponent-slip-link opponent-no-replay");
        item.append(node("strong", "", label), node("span", "", sentence), node("span", "opponent-watch-action", "No replay in demo"));
        elements.opponentSlips.append(item);
      }
    }
  }
  const slips = detail.slips || [];
  const candidates = recentFirstSlips(slips).slice(0, 3);
  if (!candidates.length) {
    if (!episodes.length) elements.opponentSlips.append(node("p", "", "No opponent slips are available to review."));
    return;
  }
  elements.opponentSlips.append(node("h3", "opponent-slip-heading", "Other slips"));
  for (const slip of candidates) {
    const gameNumber = slip.game === null || slip.game === undefined ? "?" : number(slip.game, 0);
    const event = [slip.date || "Date not recorded", slip.event, `Game ${gameNumber}`, `vs ${publicTeamName(slip.opponent_id, slip.opponent, "another team")}`, slipKindLabel(slip.kind), formatTime(slip.start)].filter(Boolean).join(" · ");
    if (slip.frames?.length) {
      const link = node("a", "opponent-slip-link");
      link.href = addressFor("slips", opponent.team, null, { kind: slip.kind, gameId: slip.game_id, start: slip.start });
      link.append(node("strong", "", event), node("span", "", slip.text || "Review this slip."), node("span", "opponent-watch-action", "Watch replay"));
      elements.opponentSlips.append(link);
    } else {
      const item = node("div", "opponent-slip-link opponent-no-replay");
      item.append(node("strong", "", event), node("span", "", slip.text || "Review this slip."), node("span", "opponent-watch-action", "No replay in demo"));
      elements.opponentSlips.append(item);
    }
  }
}

function renderOverview() {
  const team = state.team;
  elements.summary.textContent = summarySentence(team);
  elements.rateSentence.textContent = `${formatRate(team.rate)} slips per 10 minutes at risk. League: ${formatRate(state.index.league?.rate)}. Risk minutes run from 12:00 to 90 seconds before game end.`;
}

function titleCase(value) {
  return String(value || "unknown").replaceAll("-", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

function detailsFor(slip) {
  const describe = (value) => {
    const lead = Number(value) || 0;
    return lead === 0 ? "even" : `${number(Math.abs(lead), 0)} gold ${lead < 0 ? "behind" : "ahead"}`;
  };
  return `From ${describe(slip.lead_before)} to ${describe(slip.lead_after)}. Lost ${number(slip.lost, 0)} gold in 90 seconds.`;
}

function renderSlipList(selectDefault = false) {
  const oneDownView = state.kindFilter === "one-down";
  const baronView = state.kindFilter === "baron-down";
  const slips = oneDownView
    ? state.detail?.episodes || []
    : baronView ? state.detail?.baron_film || [] : state.detail?.slips || [];
  const filterKind = baronView || oneDownView ? "all" : state.kindFilter;
  const filtered = filterSlips(slips, filterKind, elements.lostFilter.checked)
    .filter((slip) => !elements.hasReplayFilter.checked || slip.frames?.length);
  const visible = oneDownView ? orderedEpisodeCases(filtered) : baronView ? replayFirstSlips(filtered) : recentFirstSlips(filtered);
  const displayed = visible.slice(0, state.listLimit);
  if (selectDefault || !displayed.includes(state.selectedSlip)) {
    const previousSlip = state.selectedSlip;
    state.selectedSlip = displayed.find((slip) => slip.frames?.length) || displayed[0] || null;
    state.currentTime = Number(state.selectedSlip?.frames?.[0]?.t) || 0;
    if (previousSlip !== state.selectedSlip) pause();
  }
  const itemName = oneDownView ? "episodes" : baronView ? "Barons" : "slips";
  elements.count.textContent = `${number(Math.min(state.listLimit, visible.length), 0)} of ${number(slips.length, 0)} ${itemName}`;
  elements.list.replaceChildren();
  if (!visible.length) {
    elements.list.append(node("p", "no-slips", oneDownView
      ? slips.length ? "No episodes match these filters." : "No one-down episodes were found for this team."
      : baronView ? slips.length ? "No Barons match these filters." : "No Baron film was found for this team."
      : slips.length ? "No slips match these filters." : "No slips were found for this team."));
  } else {
    for (const slip of displayed) {
      const button = node("button", "slip-entry");
      button.type = "button";
      button.setAttribute("aria-pressed", String(slip === state.selectedSlip));
      const heading = node("div", "slip-entry-title");
      heading.append(node("strong", "", `${formatTime(slip.start)} vs ${publicTeamName(slip.opponent_id, slip.opponent_name || slip.opponent, "another team")}`));
      if (slip.frames?.length) heading.append(node("span", "replay-badge", "Has replay"));
      heading.append(node("span", "", slip.won ? "Won" : "Lost"));
      const gameNumber = slip.game === null || slip.game === undefined ? "?" : number(slip.game, 0);
      const metadata = [slip.date || "Date not recorded", `Game ${gameNumber}`, `${titleCase(slip.side)} side`];
      if (slip.event) metadata.push(`${slip.event}${slip.stage ? `, ${slip.stage}` : ""}`);
      button.append(
        heading,
        node("p", "slip-meta", metadata.join(" · ")),
        node("p", "", slip.text || (oneDownView ? episodeDetails(slip) : "Lead dropped by 1,500 gold or more.")),
      );
      button.addEventListener("click", () => {
        state.selectedSlip = slip;
        state.currentTime = Number(slip.frames?.[0]?.t) || 0;
        pause();
        renderSlipList();
        elements.replayTitle.focus();
        elements.replayTitle.scrollIntoView?.({ behavior: "smooth", block: "start" });
      });
      elements.list.append(button);
    }
    if (visible.length > state.listLimit) {
      const more = node("button", "show-more", "Show more");
      more.type = "button";
      more.addEventListener("click", () => {
        state.listLimit += 10;
        renderSlipList();
      });
      elements.list.append(more);
    }
  }
  renderReplay();
}

let frameSource = null;
let normalizedFrames = [];

function frameList() {
  const source = state.selectedSlip?.frames || [];
  if (source !== frameSource) {
    frameSource = source;
    const context = state.selectedSlip ? gameContext(state.selectedSlip) : {};
    normalizedFrames = source.map((frame) => {
      if (!frame.p) return frame;
      const players = {};
      (context.player_order || []).forEach((playerId, index) => {
        const [x, y, alive] = frame.p[index] || [];
        players[playerId] = { x, y, alive };
      });
      const gold = {};
      (context.team_order || []).forEach((teamId, index) => { gold[teamId] = frame.g?.[index]; });
      return { t: frame.t, players, gold, events: frame.e || [] };
    });
  }
  return normalizedFrames;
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
  const playerInitials = assignPlayerInitials(players);
  elements.mapDescription.textContent = describeMapPlayers(frame, players, context.teams || {}, studiedTeam);
  const mapped = [];
  for (const [playerId, position] of Object.entries(frame.players || {})) {
    const player = players[playerId];
    if (!player) continue;
    let coordinates = position;
    if ((!Number.isFinite(coordinates?.x) || !Number.isFinite(coordinates?.y)) && position?.alive === false) {
      const death = (slip.deaths || []).find((item) => item.name === player.name && item.at && item.t <= frame.t);
      if (death) coordinates = death.at;
    }
    if (!Number.isFinite(coordinates?.x) || !Number.isFinite(coordinates?.y)) continue;
    mapped.push({ playerId, player, position, point: mapPoint(coordinates.x, coordinates.y) });
  }
  const points = separatePoints(mapped.map(({ point }) => point));
  mapped.forEach(({ playerId, player, position }, index) => {
    const point = points[index];
    const group = svgElement("g", { "aria-label": `${player.name || player.champion || "Player"}${position.alive === false ? ", dead" : ""}` });
    const studied = String(player.team) === studiedTeam;
    const perspective = studied ? "studied" : "opponent";
    if (position.alive === false) {
      group.append(
        svgElement("line", { x1: point.x - 8, y1: point.y - 8, x2: point.x + 8, y2: point.y + 8, class: `player-dead player-${perspective}` }),
        svgElement("line", { x1: point.x + 8, y1: point.y - 8, x2: point.x - 8, y2: point.y + 8, class: `player-dead player-${perspective}` }),
      );
    } else {
      const classes = `player-shape player-${perspective}`;
      const shape = studied
        ? svgElement("circle", { cx: point.x, cy: point.y, r: 22, class: classes })
        : svgElement("polygon", { points: `${point.x},${point.y - 26} ${point.x + 26},${point.y} ${point.x},${point.y + 26} ${point.x - 26},${point.y}`, class: classes });
      const markerInitials = svgElement("text", { x: point.x, y: point.y, class: "player-initials" });
      markerInitials.textContent = playerInitials[playerId] || "?";
      group.append(shape, markerInitials);
    }
    elements.players.append(group);
  });
  renderPlayerList(frame, players);
}

function renderPlayerList(frame, players) {
  elements.playerList.replaceChildren();
  const initials = assignPlayerInitials(players);
  const studiedTeam = String(state.detail?.team ?? "");
  const orderedPlayers = Object.entries(players).sort(([, left], [, right]) => {
    const leftOurs = String(left.team) === studiedTeam;
    const rightOurs = String(right.team) === studiedTeam;
    return Number(rightOurs) - Number(leftOurs);
  });
  for (const [playerId, player] of orderedPlayers) {
    const dead = frame.players?.[playerId]?.alive === false;
    const ours = String(player.team) === studiedTeam;
    const entry = node("li", `player-list-entry${dead ? " player-is-dead" : ""}`);
    const name = node("span", "player-list-details");
    name.append(
      node("strong", "", player.champion || "Champion unknown"),
      node("span", "", player.name || "Player"),
    );
    entry.append(
      node("span", `player-list-initials ${ours ? "player-list-yours" : "player-list-theirs"}`, initials[playerId] || "?"),
      name,
      node("span", "player-list-dead-mark", dead ? "×" : ""),
    );
    elements.playerList.append(entry);
  }
}

function renderTowers(frame, slip) {
  const context = gameContext(slip);
  const towers = towerPositions();
  const visible = new Set(visibleTowerIds(towers, context.towers, frame.t));
  elements.towers.replaceChildren();
  for (const tower of towers) {
    if (!visible.has(tower.id)) continue;
    elements.towers.append(svgElement("rect", {
      x: tower.x - 6,
      y: tower.y - 6,
      width: 12,
      height: 12,
      "data-tower-id": tower.id,
      class: `map-tower map-tower-${tower.id.split("-")[0]}`,
    }));
  }
}

function eventCaption(frame, slip) {
  const context = gameContext(slip);
  const headcounts = aliveHeadcountCaption(frame, context.players || {}, context.teams || {}, state.detail.team);
  const prefix = `${formatTime(frame.t)}${headcounts ? ` · ${headcounts}` : ""}`;
  if (!frame.events?.length) {
    const lead = leadAtFrame(frame, slip);
    const leadText = lead === null ? "Match replay" : lead < 0
      ? `${number(Math.abs(lead), 0)} gold behind`
      : lead > 0 ? `${number(lead, 0)} gold ahead` : "Even gold";
    return `${prefix} · ${leadText}`;
  }
  const eventText = replayCaption(frame.events.slice(-1), frame.t, context.players || {}, context.teams || {})
    .replace(/^\d+:\d+\s*/, "");
  return `${prefix} · ${eventText}`;
}

function renderReplayMarkers(slip, frames) {
  elements.sliderMarkers.replaceChildren();
  elements.leadMarkers.replaceChildren();
  if (!frames.length) return;
  const first = frames[0].t;
  const last = frames.at(-1).t;
  const duration = Math.max(1, last - first);
  const visibleMarkers = replayMarkers(slip).filter((marker) => marker.at >= first && marker.at <= last);
  const trackWidth = elements.slider.getBoundingClientRect().width || 440;
  const markerLayout = replayMarkerLayout(visibleMarkers, first, last, trackWidth);
  const chartHeight = Math.max(70, 67 + (Math.max(0, ...markerLayout.map((marker) => marker.row)) + 1) * 13);
  elements.leadMarkers.parentElement.setAttribute("viewBox", `0 0 640 ${chartHeight}`);
  const markerSpace = (Math.max(0, ...markerLayout.map((marker) => marker.row)) + 1) * 11 + 4;
  elements.slider.parentElement.style.setProperty("--marker-space", `${markerSpace}px`);
  for (const marker of markerLayout) {
    const fraction = Math.max(0, Math.min(1, (marker.at - first) / duration));
    const sliderMark = node("span", "replay-slider-marker", marker.label);
    sliderMark.style.left = `${marker.labelCenter}px`;
    sliderMark.style.top = `${marker.row * 11}px`;
    sliderMark.style.setProperty("--marker-line-height", `${Math.max(3, markerSpace - marker.row * 11 - 11)}px`);
    sliderMark.style.transform = "translateX(-50%)";
    elements.sliderMarkers.append(sliderMark);
    const x = 20 + fraction * 600;
    elements.leadMarkers.append(
      svgElement("line", { x1: x, y1: 15, x2: x, y2: 58, class: "lead-event-marker" }),
    );
    const label = svgElement("text", {
      x,
      y: 67 + marker.row * 13,
      "text-anchor": fraction < 0.1 ? "start" : fraction > 0.9 ? "end" : "middle",
      class: "lead-event-label",
    });
    label.textContent = marker.label;
    elements.leadMarkers.append(label);
  }
}

function renderGoldLine(slip, frames) {
  const values = frames.map((frame) => leadAtFrame(frame, slip));
  const known = values.filter((value) => value !== null);
  if (!known.length) {
    elements.leadLine.setAttribute("d", "");
    elements.leadDot.setAttribute("visibility", "hidden");
    elements.leadValue.textContent = "Not recorded";
    elements.leadStartValue.textContent = "—";
    elements.leadEndValue.textContent = "—";
    return;
  }
  const scale = Math.max(100, ...known.map((value) => Math.abs(value)));
  const points = values.map((value, index) => {
    if (value === null) return null;
    return { x: 20 + (frames.length < 2 ? 300 : (frames[index].t - frames[0].t) / Math.max(1, frames.at(-1).t - frames[0].t) * 600), y: 38 - value / scale * 28, value };
  });
  elements.leadLine.setAttribute("d", linePath(points.map((point) => point ? [point.x, point.y] : null)));
  elements.leadStartValue.textContent = number(known[0], 0);
  elements.leadEndValue.textContent = number(known.at(-1), 0);
  const interpolated = interpolateReplayFrame(frames, state.currentTime);
  const currentValue = interpolated ? leadAtFrame(interpolated, slip) : null;
  if (currentValue !== null) {
    const fraction = (state.currentTime - frames[0].t) / Math.max(1, frames.at(-1).t - frames[0].t);
    elements.leadDot.setAttribute("cx", 20 + Math.max(0, Math.min(1, fraction)) * 600);
    elements.leadDot.setAttribute("cy", 38 - currentValue / scale * 28);
    elements.leadDot.setAttribute("visibility", "visible");
    elements.leadValue.textContent = currentValue === 0
      ? "Even gold"
      : `${number(Math.abs(currentValue), 0)} gold ${currentValue < 0 ? "behind" : "ahead"}`;
  } else {
    elements.leadDot.setAttribute("visibility", "hidden");
    elements.leadValue.textContent = "Not recorded";
  }
}

function renderFrame() {
  const slip = state.selectedSlip;
  const frames = frameList();
  if (!slip || !frames.length) return;
  state.currentTime = Math.max(frames[0].t, Math.min(state.currentTime, frames.at(-1).t));
  const frame = interpolateReplayFrame(frames, state.currentTime);
  renderReplayMarkers(slip, frames);
  renderTowers(frame, slip);
  renderPlayers(frame, slip);
  renderGoldLine(slip, frames);
  elements.slider.min = String(frames[0].t);
  elements.slider.max = String(frames.at(-1).t);
  elements.slider.value = String(state.currentTime);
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
    elements.playerList.replaceChildren();
    elements.playerList.hidden = true;
    elements.mapLegend.hidden = true;
    elements.replayEmpty.hidden = false;
    elements.caption.hidden = false;
    elements.replayEmpty.textContent = "No slips to replay for this team.";
    elements.replayContext.textContent = "";
    elements.caption.textContent = "Choose another team or check the filters.";
    return;
  }
  const gameNumber = slip.game === null || slip.game === undefined ? "?" : number(slip.game, 0);
  elements.replayContext.textContent = `${slip.date || "Date not recorded"} · Game ${gameNumber}`;
  if (!frames.length) {
    elements.map.hidden = true;
    elements.chartWrap.hidden = true;
    elements.controls.hidden = true;
    elements.playerList.replaceChildren();
    elements.playerList.hidden = true;
    elements.mapLegend.hidden = true;
    elements.replayEmpty.hidden = false;
    elements.replayEmpty.textContent = `No replay for this one in the demo. What happened: ${slip.text || detailsFor(slip)}`;
    elements.caption.hidden = true;
    return;
  }
  elements.replayEmpty.hidden = true;
  elements.caption.hidden = false;
  elements.playerList.hidden = false;
  elements.mapLegend.hidden = false;
  elements.map.hidden = false;
  elements.chartWrap.hidden = false;
  elements.controls.hidden = false;
  const contextTeams = gameContext(slip).teams || {};
  const teamEntries = Object.entries(contextTeams);
  const teamId = String(state.detail.team);
  const picked = contextTeams[teamId];
  const opponentEntry = teamEntries.find(([id]) => id !== teamId);
  const opponent = opponentEntry?.[1];
  const opponentId = opponentEntry?.[0];
  const pickedName = publicTeamName(teamId, picked?.name, "Picked team");
  const opponentName = publicTeamName(opponentId, opponent?.name, "Opponent");
  const pickedSide = picked?.side === "red" ? "red" : "blue";
  elements.blueBase.classList.toggle("map-base-studied", pickedSide === "blue");
  elements.blueBase.classList.toggle("map-base-opponent", pickedSide !== "blue");
  elements.redBase.classList.toggle("map-base-studied", pickedSide === "red");
  elements.redBase.classList.toggle("map-base-opponent", pickedSide !== "red");
  elements.blueTeamLabel.textContent = `${pickedSide === "blue" ? pickedName : opponentName} (green circles)`;
  elements.redTeamLabel.textContent = `${pickedSide === "red" ? pickedName : opponentName} (red diamonds)`;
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
  if (state.currentTime >= frames.at(-1).t) state.currentTime = frames[0].t;
  pause();
  elements.play.textContent = "Pause";
  elements.play.setAttribute("aria-label", "Pause replay");
  renderFrame();
  state.lastTick = performance.now();
  state.timer = window.setInterval(() => {
    const now = performance.now();
    state.currentTime += (now - state.lastTick) / 1000 * state.speed;
    state.lastTick = now;
    if (state.currentTime >= frames.at(-1).t) {
      state.currentTime = frames.at(-1).t;
      renderFrame();
      pause();
      return;
    }
    renderFrame();
  }, 30);
}

function setSpeed(speed) {
  state.speed = speed;
  document.querySelectorAll("[data-speed]").forEach((button) => {
    button.setAttribute("aria-pressed", String(Number(button.dataset.speed) === speed));
  });
  if (state.timer !== null) {
    pause();
    play();
  }
}

function installControls() {
  $("#practice-print").addEventListener("click", () => printWithFallback(window, elements.practicePrintNote));
  elements.play.addEventListener("click", () => state.timer === null ? play() : pause());
  elements.slider.addEventListener("input", () => {
    pause();
    state.currentTime = Number(elements.slider.value);
    renderFrame();
  });
  document.querySelectorAll("[data-speed]").forEach((button) => {
    button.addEventListener("click", () => setSpeed(Number(button.dataset.speed)));
  });
  elements.hasReplayFilter.addEventListener("change", () => {
    state.listLimit = 10;
    renderSlipList();
  });
  elements.lostFilter.addEventListener("change", () => {
    state.listLimit = 10;
    renderSlipList();
  });
  document.addEventListener("keydown", (event) => {
    const ownControls = Boolean(event.target.closest?.("#replay-controls"));
    if (!ownControls && !isReplayShortcutTarget(event.target)) return;
    const frames = frameList();
    if (!frames.length) return;
    if (event.code === "Space") {
      if (event.target === elements.play) return;
      event.preventDefault();
      if (event.repeat) return;
      state.timer === null ? play() : pause();
    } else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      event.preventDefault();
      pause();
      const step = event.key === "ArrowRight" ? 3 : -3;
      state.currentTime = Math.max(frames[0].t, Math.min(frames.at(-1).t, state.currentTime + step));
      renderFrame();
    } else if (["1", "4", "8"].includes(event.key)) {
      event.preventDefault();
      setSpeed(Number(event.key));
    }
  });
}

installControls();
loadIndex().catch(showLoadError);
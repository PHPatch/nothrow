import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import test from "node:test";
import {
  addressFor,
  aliveHeadcountCaption,
  assignPlayerInitials,
  episodeFilmAction,
  episodeOpponentSentence,
  episodeOutcomeLines,
  episodeTakeLine,
  defaultTeam,
  displayTeamName,
  describeMapPlayers,
  episodeDetails,
  filterSlips,
  formatNumber,
  formatRate,
  formatTime,
  interpolateReplayFrame,
  isLatestRequest,
  isReplayShortcutTarget,
  ledGameBuckets,
  lessonKindsByLossShare,
  linePath,
  practiceSlipReplayNote,
  practiceSlipReplays,
  printWithFallback,
  replayMarkers,
  replayMarkerLayout,
  prioritizedEpisodeReplays,
  mapPoint,
  opponentSentence,
  parseAddress,
  periodRate,
  proofHeadlineLines,
  proofCaseCoverage,
  proofLedLossAnswer,
  practiceLeagueSentence,
  practiceRecommendation,
  orderedEpisodeCases,
  recentFirstSlips,
  replayFirstSlips,
  recentOpponent,
  replayCaption,
  replayTeamPerspective,
  resolveAddress,
  slipListTitle,
  slipKindLabel,
  slipPeriodIndex,
  summarySentence,
  separatePoints,
  towerPositions,
  visibleTowerIds,
} from "../web/core.js";

const root = fileURLToPath(new URL("..", import.meta.url));
const eslintEntry = `${root}/node_modules/eslint/bin/eslint.js`;

test("formats replay time as minutes and zero-padded seconds", () => {
  assert.equal(formatTime(0), "0:00");
  assert.equal(formatTime(545), "9:05");
  assert.equal(formatTime(1574), "26:14");
  assert.equal(formatTime(-1), "0:00");
});

test("formats counts with grouping and low rates with two decimal places", () => {
  assert.equal(formatNumber(3000378), "3,000,378");
  assert.equal(formatRate(0.5), "0.50");
  assert.equal(formatRate(0.62), "0.62");
});

test("picked-team second-death replay wording uses its own episode counts and marks small samples", () => {
  const teamCounts = { opponent_takes: 3, episodes: 10 };
  const leagueCounts = { opponent_takes: 82, episodes: 209 };

  assert.deepEqual(episodeFilmAction("Cloud9 Kia", teamCounts), {
    text: "Cloud9 Kia: they took Baron after 3 of 10 second deaths. Watch",
    smallSample: true,
  });
  assert.deepEqual(episodeFilmAction("Cloud9 Kia", { opponent_takes: 0, episodes: 4 }), {
    text: "Cloud9 Kia: 0 of 4 second deaths cost Baron. Watch their cases",
    smallSample: true,
  });
  assert.notEqual(teamCounts.opponent_takes, leagueCounts.opponent_takes);
});

test("episode outcome lines put team counts first and league counts underneath", () => {
  assert.deepEqual(episodeOutcomeLines(
    { episodes: 10, opponent_takes: 3, leader_takes: 1 },
    { episodes: 209, opponent_takes: 82, leader_takes: 15 },
  ), [
    "They took Baron: 3 of 10",
    "All teams: 82 of 209, 39%",
    "You took it: 1 of 10",
    "All teams: 15 of 209, 7%",
  ]);
});

const proofIndex = ({
  second = { opponent_takes: 12, episodes: 40 },
  alone = { opponent_takes: 3, episodes: 30 },
  traded = { opponent_takes: 2, episodes: 20 },
  ratio = 2.7,
  seasons = { "2024": { adjusted: { lower: 1.2 } }, "2025": { adjusted: { lower: 1.1 } } },
} = {}) => ({
  lessons: {
    episodes: {
      by_group: { second, alone, traded },
      adjusted: { ratio },
      by_season: seasons,
    },
  },
});

test("Proof starts with the three plain-language findings and data-backed counts", () => {
  assert.deepEqual(proofHeadlineLines(proofIndex()), [
    "Held up: after a second death they took Baron in 12 of 40 cases, against 5 of 50 without one. At the same time and lead that is 2.7 times as often, and it held in both seasons.",
    "Held up in part: lost leads carried over between halves, but most of that link is team strength.",
    "Not shown: how often teams let leads slip, and the kinds of slip.",
  ]);
});

test("Proof headline changes when the episode counts and adjusted ratio change", () => {
  assert.deepEqual(proofHeadlineLines(proofIndex({
    second: { opponent_takes: 19, episodes: 42 },
    alone: { opponent_takes: 4, episodes: 31 },
    traded: { opponent_takes: 5, episodes: 49 },
    ratio: 2.4,
    seasons: { "2024": { adjusted: { lower: 1.2 } }, "2025": { adjusted: { lower: 0.9 } } },
  })), [
    "Held up: after a second death they took Baron in 19 of 42 cases, against 9 of 80 without one. At the same time and lead that is 2.4 times as often.",
    "Held up in part: lost leads carried over between halves, but most of that link is team strength.",
    "Not shown: how often teams let leads slip, and the kinds of slip.",
  ]);
});

test("Proof omits the first line when a required number is missing", () => {
  assert.deepEqual(proofHeadlineLines(proofIndex({ ratio: null })), [
    "Held up in part: lost leads carried over between halves, but most of that link is team strength.",
    "Not shown: how often teams let leads slip, and the kinds of slip.",
  ]);
});

test("Proof case coverage is calculated from all cases and the teams listed", () => {
  assert.equal(proofCaseCoverage({
    lessons: { episodes: { summary: { episodes: 535 } } },
    teams: [
      { episode_summary: { episodes: 100 } },
      { episode_summary: { episodes: 428 } },
    ],
  }), "535 cases in all; 528 belong to the 2 teams listed here, 7 to teams that led in fewer than 10 matches, which are not listed.");
});

test("Film session only shows the named kind's biggest slips that have a replay", () => {
  const slips = [
    { kind: "objective", lost: 9000, game_id: "objective-big", frames: [{ t: 1 }] },
    { kind: "fight", lost: 4000, game_id: "fight-top", frames: [{ t: 2 }] },
    { kind: "fight", lost: 3000, game_id: "fight-no-frame" },
    { kind: "caught", lost: 8000, game_id: "caught-big", frames: [{ t: 3 }] },
    { kind: "fight", lost: 2000, game_id: "fight-next", frames: [{ t: 4 }] },
    { kind: "fight", lost: 1000, game_id: "fight-last", frames: [{ t: 5 }] },
  ];

  assert.deepEqual(practiceSlipReplays(slips, "fight").map((slip) => slip.game_id), [
    "fight-top", "fight-next", "fight-last",
  ]);
  assert.deepEqual(practiceSlipReplays(slips, "missing"), []);
  assert.equal(practiceSlipReplayNote(1), "1 of these has a replay in this demo.");
  assert.equal(practiceSlipReplayNote(0), "No replay of this kind in this demo");
});

test("built history reports the outside Proof finding and readable phone stages", () => {
  const page = readFileSync(`${root}/web/index.html`, "utf8");
  const styles = readFileSync(`${root}/web/style.css`, "utf8");
  const app = readFileSync(`${root}/web/app.js`, "utf8");
  const readme = readFileSync(`${root}/README.md`, "utf8");
  const history = readFileSync(`${root}/docs/junie/README.md`, "utf8");

  assert.ok(page.includes("JetBrains Junie wrote the code of NoThrow, step by step, from written tasks. From step 7 on, the result was checked outside Junie on the real matches, and the faults went back as the next task."));
  assert.ok(page.includes("Step 25 brought the Proof data back and added a page check that would have caught it."));
  for (const label of ["What was asked", "What the check found", "What changed"]) {
    assert.ok(page.includes(`data-label="${label}"`));
  }
  assert.match(styles, /@media \(max-width: 700px\) \{[\s\S]*?\.built-history-wrap \{[^}]*overflow-x: visible;/);
  assert.match(styles, /\.built-history td::before \{[^}]*content: attr\(data-label\)/);
  assert.match(styles, /\.practice-example-link \{[^}]*text-decoration: none/);
  assert.match(styles, /\.practice-example-link strong \{[^}]*text-decoration: underline/);
  assert.match(styles, /\.practice-watch-button \{[^}]*border: 1px solid/);
  assert.ok(readme.includes("We looked at 535 cases in 441 professional matches (GRID data, 2025 and 2026) where a leading team lost its first player while Baron was up. When a second player died within 20 seconds, the opponent went on to take Baron in 82 of 212 cases (39%); when nobody else died, 30 of 210 (14%); after a trade, 3 of 113 (3%)."));
  assert.match(app, /practice-episode-counts \$\{tone\}/);
  assert.match(history, /\| 27 \| \[p27\]/);
  assert.match(history, /\| 30 \| Make the Proof headline data-driven/);
});

test("one-down replay marker builder handles all three episode groups", () => {
  const sampleEpisodes = [
    { group: "second", markers: { first_death: 100, second_death_or_trade: 108, baron_take: 141 } },
    { group: "traded", markers: { first_death: 200, second_death_or_trade: 211, baron_take: 245 } },
    { group: "alone", markers: { first_death: 300, second_death_or_trade: null, baron_take: null } },
  ];

  assert.deepEqual(sampleEpisodes.map(replayMarkers), [
    [
      { at: 100, label: "1st death" },
      { at: 108, label: "2nd death" },
      { at: 141, label: "Baron" },
    ],
    [
      { at: 200, label: "1st death" },
      { at: 211, label: "trade" },
      { at: 245, label: "Baron" },
    ],
    [{ at: 300, label: "1st death" }],
  ]);
});

test("one-down episode details say what happened next without hindsight", () => {
  assert.deepEqual([
    { group: "second", outcome: "opponent" },
    { group: "traded", outcome: "leader" },
    { group: "alone", outcome: "nobody" },
  ].map(episodeDetails), [
    "A second player died within 20 seconds. They took Baron.",
    "An opponent also died within 20 seconds. You took Baron.",
    "Nobody else died within 20 seconds. Nobody took Baron in the next minute.",
  ]);
});

test("episode panels show the complementary Baron take with its matching count", () => {
  assert.equal(episodeTakeLine({ episodes: 209, leader_takes: 15 }, "leader", "You take it"), "You take it 7% (15 of 209).");
  assert.equal(episodeTakeLine({ episodes: 217, leader_takes: 17 }, "leader", "You take it"), "You take it 8% (17 of 217).");
  assert.equal(episodeTakeLine({ episodes: 109, opponent_takes: 3 }, "opponent", "They take it"), "They take it 3% (3 of 109).");
});

test("film choice reserves room for a recent traded Baron answer after up to three second deaths", () => {
  const episode = (id, date, group, outcome, replay = true) => ({
    id, date, group, outcome, ...(replay ? { frames: [{ t: 1 }] } : {}),
  });
  const episodes = [
    episode("old-alone", "2025-01-01", "alone", "opponent"),
    episode("second-old", "2025-01-02", "second", "opponent"),
    episode("second-new", "2025-01-04", "second", "opponent"),
    episode("second-middle", "2025-01-03", "second", "opponent"),
    episode("no-replay", "2025-01-06", "second", "opponent", false),
    episode("traded-answer", "2025-01-05", "traded", "leader"),
  ];

  assert.deepEqual(prioritizedEpisodeReplays(episodes).map((item) => item.id), [
    "second-new", "second-middle", "second-old", "traded-answer",
  ]);
});

test("one-down cases put second-death Baron losses first, then traded wins, then newest cases", () => {
  const episode = (id, date, group, outcome) => ({ id, date, group, outcome });
  const episodes = [
    episode("old-alone", "2025-01-01", "alone", "nobody"),
    episode("second-old", "2025-01-02", "second", "opponent"),
    episode("second-new", "2025-01-04", "second", "opponent"),
    episode("second-middle", "2025-01-03", "second", "opponent"),
    episode("second-other", "2025-01-06", "second", "leader"),
    episode("traded-answer", "2025-01-05", "traded", "leader"),
    episode("traded-other", "2025-01-07", "traded", "opponent"),
    episode("latest-alone", "2025-01-08", "alone", "opponent"),
  ];

  assert.deepEqual(orderedEpisodeCases(episodes).map((item) => item.id), [
    "second-new", "second-middle", "second-old", "traded-answer",
    "latest-alone", "traded-other", "second-other", "old-alone",
  ]);
});

test("opponent episode wording names both teams and describes the second player", () => {
  assert.equal(episodeOpponentSentence({
    team_name: "Gen.G Esports",
    opponent_name: "KT Rolster",
    group: "second",
    outcome: "opponent",
  }), "Gen.G Esports lost a second player. KT Rolster took Baron.");
});

test("displayed team names resolve numeric ids and never fall back to an id", () => {
  const teams = [{ team: "340", name: "340" }];
  assert.equal(displayTeamName("340", teams), "Unknown team");
  assert.equal(displayTeamName("47499", teams), "Unknown team");
  assert.doesNotMatch(replayCaption([{ t: 10, kind: "baron", team: "340" }], 10, {}, { 340: { name: "340" } }), /340/);
});

test("crowded replay markers move to separate label rows and retain the first-death marker", () => {
  const layout = replayMarkerLayout([
    { at: 5, label: "1st death" },
    { at: 5.1, label: "2nd death" },
    { at: 5.2, label: "Baron" },
  ], 0, 10, 120);
  assert.deepEqual(layout.map(({ label, row }) => [label, row]), [
    ["1st death", 0], ["2nd death", 1], ["Baron", 2],
  ]);
});

test("long replay labels stay within the slider at either edge", () => {
  const layout = replayMarkerLayout([
    { at: 0, label: "Slip · lost 5,175 gold" },
    { at: 100, label: "Baron" },
  ], 0, 100, 120);

  assert.ok(layout[0].labelCenter >= layout[0].labelWidth / 2);
  assert.ok(layout[1].labelCenter + layout[1].labelWidth / 2 <= 120);
});

test("led-loss proof wording follows whether the middle 95% includes zero", () => {
  assert.equal(proofLedLossAnswer({ average: 0.43, middle_95: { low: 0.18, high: 0.64 } }),
    "Partly. Teams that lost more leads in one half of their matches tended to in the other: the link averaged 0.43. Most of that is team strength (see below).");
  assert.match(proofLedLossAnswer({ average: 0.12, middle_95: { low: -0.08, high: 0.3 } }), /^Not from this data\./);
  assert.doesNotMatch(proofLedLossAnswer({ average: 0.12, middle_95: { low: 0.01, high: 0.3 } }), /Not from this data/);
  assert.match(proofLedLossAnswer({ average: -0.2, middle_95: { low: -0.4, high: -0.03 } }), /^No\./);
});

test("projects feed coordinates with y up and maps tower positions", () => {
  const baron = mapPoint(4936, 10388);
  const dragon = mapPoint(9866, 4414);
  assert.ok(Math.abs(baron.x - 200) < 1);
  assert.ok(Math.abs(baron.y - 236) < 1);
  assert.ok(Math.abs(dragon.x - 384) < 1);
  assert.ok(Math.abs(dragon.y - 456) < 1);
  const towers = towerPositions();
  assert.equal(towers.length, 22);
  assert.deepEqual(towers.find((tower) => tower.id === "blue-turret-top-1").feed, { x: 1000, y: 10400 });
  assert.deepEqual(towers.find((tower) => tower.id === "red-turret-base-2").feed, { x: 13100, y: 12600 });
  assert.equal(visibleTowerIds(towers, [{ t: 10, kind: "tower", tower: "blue-turret-top-1" }], 9).length, 22);
  assert.equal(visibleTowerIds(towers, [{ t: 10, kind: "tower", tower: "blue-turret-top-1" }], 10).includes("blue-turret-top-1"), false);
});

test("nudges overlapping map players apart by a small deterministic distance", () => {
  const [first, second] = separatePoints([{ x: 100, y: 100 }, { x: 100, y: 100 }]);
  const distance = Math.hypot(first.x - second.x, first.y - second.y);
  assert.ok(distance >= 48);
  assert.ok(distance <= 50);
});

test("summary gives the team's led-game outcome without a rate ranking", () => {
  assert.equal(
    summarySentence({ name: "Northgate", games_led: 1, led_lost: 1, slips: 1, lead_minutes: 14 }),
    "Northgate led 1 game and lost 1 of them.",
  );
});

test("empty team summary makes the lack of slips clear", () => {
  assert.equal(
    summarySentence({ name: "Northgate", games_led: 0, led_lost: 0, slips: 0, lead_minutes: 0 }),
    "Northgate did not lead any games. No leads slipped.",
  );
  assert.equal(
    summarySentence({ name: "Stonefield", games_led: 2, led_lost: 0, slips: 0, lead_minutes: 18 }),
    "Stonefield led 2 games and lost 0 of them. No leads slipped.",
  );
});

test("filters by kind and games we lost without mutating the list", () => {
  const slips = [
    { kind: "fight", won: false },
    { kind: "objective", won: true },
    { kind: "fight", won: true },
  ];
  assert.deepEqual(filterSlips(slips, "fight", true), [{ kind: "fight", won: false }]);
  assert.deepEqual(filterSlips(slips, "all", true), [slips[0]]);
  assert.deepEqual(filterSlips([], "fight"), []);
  assert.deepEqual(filterSlips([
    { kind: "fight", frames: [{ t: 1 }] },
    { kind: "fight" },
  ], "has-replay"), [{ kind: "fight", frames: [{ t: 1 }] }]);
  assert.equal(slips.length, 3);
});

test("Baron film lists replays before moments without one", () => {
  const moments = [
    { game_id: "old", date: "2025-01-01" },
    { game_id: "new", date: "2025-02-01", frames: [{ t: 1 }] },
    { game_id: "middle", date: "2025-01-15" },
    { game_id: "newer", date: "2025-03-01", frames: [{ t: 2 }] },
  ];

  assert.deepEqual(replayFirstSlips(moments).map((item) => item.game_id), ["newer", "new", "middle", "old"]);
  assert.equal(moments[0].frames, undefined);
});

test("blocked print shows a fallback only when beforeprint does not arrive", async () => {
  const listeners = new Map();
  const fakeWindow = {
    addEventListener(name, listener) { listeners.set(name, listener); },
    removeEventListener(name) { listeners.delete(name); },
    setTimeout,
    clearTimeout,
    print() {},
  };
  const notice = { hidden: true, textContent: "" };

  printWithFallback(fakeWindow, notice, 5);
  await new Promise((resolve) => setTimeout(resolve, 15));
  assert.equal(notice.hidden, false);
  assert.match(notice.textContent, /Printing is blocked in this window/);

  notice.hidden = true;
  printWithFallback(fakeWindow, notice, 5);
  listeners.get("beforeprint")();
  await new Promise((resolve) => setTimeout(resolve, 15));
  assert.equal(notice.hidden, true);
});

test("replay markers label episode deaths, trades, Baron, and slip losses", () => {
  assert.deepEqual(replayMarkers({ group: "second", markers: {
    first_death: 100, second_death_or_trade: 108, baron_take: 141,
  } }), [
    { at: 100, label: "1st death" },
    { at: 108, label: "2nd death" },
    { at: 141, label: "Baron" },
  ]);
  assert.deepEqual(replayMarkers({ group: "traded", markers: {
    first_death: 100, second_death_or_trade: 108, baron_take: 141,
  } }), [
    { at: 100, label: "1st death" },
    { at: 108, label: "trade" },
    { at: 141, label: "Baron" },
  ]);
  assert.deepEqual(replayMarkers({ start: 200, kind: "fight", text: "Lost two players." }), [
    { at: 200, label: "Slip · Lost two players" },
  ]);
  assert.deepEqual(replayMarkers({ start: 200, lost: 2500, kind: "objective" }), [
    { at: 200, label: "Slip · lost 2,500 gold" },
  ]);
});

test("alive headcount caption names both teams and updates from the current frame", () => {
  const players = {
    b1: { team: "blue" }, b2: { team: "blue" }, b3: { team: "blue" }, b4: { team: "blue" }, b5: { team: "blue" },
    r1: { team: "red" }, r2: { team: "red" }, r3: { team: "red" }, r4: { team: "red" }, r5: { team: "red" },
  };
  const teams = { red: { name: "FlyQuest" }, blue: { name: "Cloud9 Kia" } };
  const frame = { players: Object.fromEntries(Object.keys(players).map((id) => [id, { alive: id !== "b5" }])) };

  assert.equal(aliveHeadcountCaption(frame, players, teams, "blue"), "Cloud9 Kia 4 alive, FlyQuest 5 alive");
  frame.players.b5.alive = true;
  assert.equal(aliveHeadcountCaption(frame, players, teams, "blue"), "Cloud9 Kia 5 alive, FlyQuest 5 alive");
});

test("led-game buckets combine wins and losses and handle an empty team", () => {
  assert.deepEqual(ledGameBuckets({ led_games_by_slips: {
    won: { "0": 2, "1": 1, "2+": 0 },
    lost: { "0": 1, "1": 0, "2+": 3 },
  } }), [
    { bucket: "0", count: 3, won: 2, lost: 1 },
    { bucket: "1", count: 1, won: 1, lost: 0 },
    { bucket: "2+", count: 3, won: 0, lost: 3 },
  ]);
  assert.deepEqual(ledGameBuckets({}), [
    { bucket: "0", count: 0, won: 0, lost: 0 },
    { bucket: "1", count: 0, won: 0, lost: 0 },
    { bucket: "2+", count: 0, won: 0, lost: 0 },
  ]);
});

test("practice picks the kind with most lost games, then gold lost", () => {
  const slips = [
    { kind: "fight", lost: 3000 },
    { kind: "fight", lost: 500 },
    { kind: "caught", lost: 2000 },
    { kind: "caught", lost: 2000 },
    { kind: "objective", lost: 1000 },
  ];
  const recommendation = practiceRecommendation(slips, {
    fight: { games_lost: 1 },
    caught: { games_lost: 2 },
  });
  assert.equal(recommendation.kind, "caught");
  assert.equal(recommendation.count, 2);
  assert.equal(recommendation.gold, 4000);
});

test("practice uses gold lost to break game-loss ties and shows at most three examples", () => {
  const slips = [
    { kind: "fight", lost: 3000, game: 1 },
    { kind: "fight", lost: 1000, game: 2 },
    { kind: "caught", lost: 2000, game: 3 },
    { kind: "caught", lost: 3000, game: 4 },
    { kind: "caught", lost: 0, game: 5 },
  ];
  const recommendation = practiceRecommendation(slips, {
    fight: { games_lost: 2 },
    caught: { games_lost: 2 },
  });
  assert.equal(recommendation.kind, "caught");
  assert.equal(recommendation.gold, 5000);
  assert.equal(recommendation.count, 3);
  assert.equal(recommendation.examples.length, 3);
});

test("practice still chooses a kind from fewer than five slips", () => {
  const recommendation = practiceRecommendation([
    { kind: "map", lost: 1900 },
    { kind: "fight", lost: 1700 },
    { kind: "map", lost: 1500 },
    { kind: "caught", lost: 1600 },
  ], {});
  assert.equal(recommendation.enough, true);
  assert.equal(recommendation.count, 2);
  assert.equal(recommendation.kind, "map");
  assert.deepEqual(recommendation.kinds, [
    { kind: "fight", count: 1, gold: 1700, games_lost: 0 },
    { kind: "caught", count: 1, gold: 1600, games_lost: 0 },
    { kind: "map", count: 2, gold: 3400, games_lost: 0 },
  ]);
});

test("player initials stay distinct when champion names share their first two letters", () => {
  assert.deepEqual(assignPlayerInitials({
    one: { champion: "Kaisa" },
    two: { champion: "Kalista" },
  }), { one: "KA", two: "KL" });
});

test("lesson kinds sort by the share of their games lost", () => {
  assert.deepEqual(lessonKindsByLossShare({
    fight: { games: 100, games_lost: 49 },
    "caught-objective": { games: 100, games_lost: 45 },
    objective: { games: 100, games_lost: 38 },
    caught: { games: 100, games_lost: 28 },
    map: { games: 100, games_lost: 12 },
  }), ["fight", "caught-objective", "objective", "caught", "map"]);
});

test("practice league copy reports the selected kind's league-wide loss share", () => {
  assert.equal(
    practiceLeagueSentence("fight", { fight: { games: 100, games_lost: 49 } }),
    "League-wide, teams went on to lose 49% of games with a lost fight.",
  );
});

test("the default opponent comes from the picked team's most recent matches", () => {
  const first = { team: "first", name: "First opponent" };
  const recent = { team: "recent", name: "Recent opponent" };
  assert.equal(recentOpponent([first, recent], [
    { opponent: "Recent opponent", date: "2026-03-03" },
    { opponent: "First opponent", date: "2026-03-02" },
  ]), recent);
});

test("slip period boundaries put exactly 20:00 in the 20-25 minute period", () => {
  assert.equal(slipPeriodIndex(719), -1);
  assert.equal(slipPeriodIndex(720), 0);
  assert.equal(slipPeriodIndex(1199), 0);
  assert.equal(slipPeriodIndex(1200), 1);
  assert.equal(slipPeriodIndex(1500), 2);
  assert.equal(slipPeriodIndex(1800), 3);
  assert.equal(periodRate({ slips: 4, lead_minutes: 19.9 }), null);
  assert.equal(periodRate({ slips: 4, lead_minutes: 20 }), 2);
});

test("opponent sentence reports led-game outcomes without a forecast", () => {
  const league = { led_lost: 330, games_led: 1920 };
  const sentence = opponentSentence({ name: "Gen.G Esports", led_lost: 5, games_led: 88 }, league);
  assert.equal(sentence, "Gen.G Esports led 88 games and lost 5. League: 330 of 1,920. We could not show that how often a team slips carries over to later matches.");
});

test("opponent film is ordered newest first", () => {
  const slips = [
    { date: "2025-12-01", game: 2, start: 900 },
    { date: "2026-01-02", game: 1, start: 800 },
    { date: "2026-01-02", game: 2, start: 700 },
  ];
  assert.deepEqual(recentFirstSlips(slips).map((slip) => slip.start), [700, 800, 900]);
});

test("replay frame interpolation follows real time between recorded frames", () => {
  const frame = interpolateReplayFrame([
    { t: 10, players: { p: { x: 100, y: 200, alive: true } }, gold: { blue: 1000, red: 900 }, events: [] },
    { t: 13, players: { p: { x: 400, y: 500, alive: false } }, gold: { blue: 1300, red: 900 }, events: [{ t: 13, kind: "kill" }] },
  ], 11.5);
  assert.deepEqual(frame.players.p, { x: 250, y: 350, alive: true });
  assert.deepEqual(frame.gold, { blue: 1150, red: 900 });
  assert.deepEqual(frame.events, []);
});

test("addresses preserve page, team, opponent, and encoded ids", () => {
  assert.equal(addressFor("slips", "team north"), "#slips/team%20north");
  assert.equal(addressFor("practice", "team-northgate"), "#practice/team-northgate");
  assert.equal(addressFor("opponent", "team-northgate", "team-harbor-five"), "#opponent/team-northgate/team-harbor-five");
  assert.deepEqual(parseAddress("#opponent/team-northgate/team-harbor-five"), {
    page: "opponent", team: "team-northgate", opponent: "team-harbor-five", kind: null, gameId: null, start: null,
  });
  assert.deepEqual(parseAddress("#practice/team%20north"), {
    page: "practice", team: "team north", opponent: null, kind: null, gameId: null, start: null,
  });
  assert.equal(addressFor("proof", "team north"), "#proof/team%20north");
  assert.deepEqual(parseAddress("#proof/team%20north"), {
    page: "proof", team: "team north", opponent: null, kind: null, gameId: null, start: null,
  });
  assert.equal(addressFor("built", "team north"), "#built/team%20north");
  assert.deepEqual(parseAddress("#built/team%20north"), {
    page: "built", team: "team north", opponent: null, kind: null, gameId: null, start: null,
  });
  assert.equal(addressFor("lessons", "team north"), "#lessons/team%20north");
  assert.equal(addressFor("slips", "team north", null, { kind: "fight" }), "#slips/team%20north?kind=fight");
  assert.deepEqual(parseAddress("#slips/team%20north?kind=fight&game_id=g%2F1&start=1080"), {
    page: "slips", team: "team north", opponent: null, kind: "fight", gameId: "g/1", start: 1080,
  });
});

test("default team prefers Cloud9 Kia when present", () => {
  assert.equal(defaultTeam([{ team: "first", name: "First" }, { team: "c9", name: "Cloud9 Kia" }]).team, "c9");
  assert.equal(defaultTeam([{ team: "first", name: "First" }]).team, "first");
});

test("unknown route teams and opponents resolve to available ids and a canonical address", () => {
  const teams = [{ team: "blue", name: "Blue" }, { team: "red", name: "Red" }];

  assert.deepEqual(resolveAddress("#opponent/missing/also-missing", teams), {
    page: "opponent",
    team: teams[0],
    opponent: teams[1],
    kind: null,
    gameId: null,
    start: null,
    canonical: "#opponent/blue/red",
  });
});

test("an opponent route without an opponent leaves the choice to recent-match data", () => {
  const teams = [{ team: "blue", name: "Blue" }, { team: "red", name: "Red" }];
  assert.deepEqual(resolveAddress("#opponent/blue", teams), {
    page: "opponent",
    team: teams[0],
    opponent: null,
    kind: null,
    gameId: null,
    start: null,
    canonical: "#opponent/blue",
  });
});

test("replay shortcuts leave native interactive controls to the browser", () => {
  assert.equal(isReplayShortcutTarget({ tagName: "BUTTON", closest: () => null }), false);
  assert.equal(isReplayShortcutTarget({ tagName: "SPAN", closest: () => ({ tagName: "BUTTON" }) }), false);
  assert.equal(isReplayShortcutTarget({ tagName: "DIV", closest: () => null }), true);
  assert.equal(isReplayShortcutTarget({ tagName: "DIV", isContentEditable: true, closest: () => null }), false);
});

test("only the latest team detail request may update the page", () => {
  assert.equal(isLatestRequest(3, 4), false);
  assert.equal(isLatestRequest(4, 4), true);
});

test("replay captions keep every event recorded in the same frame", () => {
  assert.equal(replayCaption([
    { t: 840, kind: "kill", killer: "b1", victim: "r1" },
    { t: 840, kind: "baron", team: "red" },
  ], 840, {
    b1: { name: "Blue One" },
    r1: { name: "Red One" },
  }, {
    red: { name: "Red Team" },
  }), "14:00 Blue One takes down Red One · 14:00 Red Team takes Baron");
});

test("picked-team replay perspective keeps legend, markers, bases, players, and captions in agreement", () => {
  for (const pickedSide of ["blue", "red"]) {
    const opponentSide = pickedSide === "blue" ? "red" : "blue";
    for (const kind of ["one-down", "fight"]) {
      const teams = {
        c9: { name: "Cloud9 Kia", side: pickedSide },
        dig: { name: "Dignitas", side: opponentSide },
      };
      const perspective = replayTeamPerspective("c9", teams);
      const players = {
        c9p: { name: "C9 Player", champion: "Aster", team: "c9" },
        digp: { name: "Dignitas Player", champion: "Bramble", team: "dig" },
      };
      const frame = { players: { c9p: { alive: true }, digp: { alive: false } } };
      const markerRoles = Object.values(players).map((player) => perspective.roleFor(player.team));
      const playerListRoles = Object.values(players).map((player) => perspective.roleFor(player.team));
      const caption = `${aliveHeadcountCaption(frame, players, teams, perspective.picked.id)} · ${replayCaption(
        [{ t: 840, kind: "baron", team: "dig" }], 840, players, teams,
      )}`;

      assert.equal(perspective.picked.legend, `Cloud9 Kia (green circles, ${pickedSide} side)`, `${kind} picked ${pickedSide}`);
      assert.equal(perspective.opponent.legend, `Dignitas (red diamonds, ${opponentSide} side)`, `${kind} picked ${pickedSide}`);
      assert.deepEqual(markerRoles, ["picked", "opponent"], `${kind} marker roles on ${pickedSide}`);
      assert.deepEqual(perspective.bases, {
        blue: pickedSide === "blue" ? "picked" : "opponent",
        red: pickedSide === "red" ? "picked" : "opponent",
      }, `${kind} bases on ${pickedSide}`);
      assert.deepEqual(playerListRoles, ["picked", "opponent"], `${kind} player list on ${pickedSide}`);
      assert.equal(describeMapPlayers(frame, players, teams, perspective.picked.id),
        "C9 Player, Cloud9 Kia, team being studied, alive. Dignitas Player, Dignitas, dead.");
      assert.equal(caption, "Cloud9 Kia 1 alive, Dignitas 0 alive · 14:00 Dignitas takes Baron");
    }
  }
});

test("one-down replay list is titled Cases", () => {
  assert.equal(slipListTitle("one-down"), "Cases");
  assert.equal(slipListTitle("all"), "Slip list");
  assert.equal(slipListTitle("fight"), "Slip list");
});

test("gold chart paths break instead of connecting across unrecorded values", () => {
  assert.equal(linePath([[0, 1], [1, 2], null, [3, 4], null, [5, 6]]), "M 0,1 L 1,2 M 3,4 M 5,6");
});

test("map player descriptions expose names, teams, and alive state as text", () => {
  assert.equal(describeMapPlayers({ players: {
    b1: { alive: true },
    r1: { alive: false },
  } }, {
    b1: { name: "Blue One", team: "blue" },
    r1: { name: "Red One", team: "red" },
  }, {
    blue: { name: "Blue Team" },
    red: { name: "Red Team" },
  }, "blue"), "Blue One, Blue Team, team being studied, alive. Red One, Red Team, dead.");
});

test("slip kinds use coach-facing labels instead of internal category names", () => {
  assert.equal(slipKindLabel("fight"), "Lost a fight");
  assert.equal(slipKindLabel("caught-objective"), "Caught, then lost an objective");
  assert.equal(slipKindLabel("objective"), "Gave up an objective");
  assert.equal(slipKindLabel("caught"), "Other catches");
  assert.equal(slipKindLabel("map"), "Lost map ground");
  assert.equal(slipKindLabel("baron-down"), "Baron, a player down");
});

test("eslint no-undef and no-unused-vars check every web JavaScript file", {
  skip: existsSync(eslintEntry) ? false : "eslint is not installed; run npm install to enable this check",
}, () => {
  const files = readdirSync(`${root}/web`)
    .filter((name) => name.endsWith(".js"))
    .map((name) => `${root}/web/${name}`);
  const result = spawnSync(process.execPath, [
    eslintEntry,
    "--no-eslintrc",
    "--env", "browser,es2022",
    "--parser-options", '{"ecmaVersion":"latest","sourceType":"module"}',
    "--rule", "no-undef:error",
    "--rule", "no-use-before-define:[2,{functions:false,classes:false,variables:false}]",
    "--rule", "no-unused-vars:error",
    ...files,
  ], { cwd: root, encoding: "utf8" });

  assert.equal(result.status, 0, `${result.stdout}${result.stderr}`);
});
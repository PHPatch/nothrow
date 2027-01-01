const PRACTICE_KINDS = ["fight", "caught-objective", "caught", "objective", "map"];

export function formatTime(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value)) return "0:00";
  const whole = Math.max(0, Math.floor(value));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

export function formatNumber(value) {
  return new Intl.NumberFormat(undefined, { maximumFractionDigits: 0 }).format(Number(value) || 0);
}

export function formatRate(value) {
  const rate = Number(value) || 0;
  return new Intl.NumberFormat(undefined, {
    minimumFractionDigits: rate < 10 ? 2 : 1,
    maximumFractionDigits: rate < 10 ? 2 : 1,
  }).format(rate);
}

export function episodeFilmAction(teamName, secondDeaths) {
  const takes = Number(secondDeaths?.opponent_takes) || 0;
  const episodes = Number(secondDeaths?.episodes) || 0;
  return {
    text: takes
      ? `${teamName}: they took Baron after ${formatNumber(takes)} of ${formatNumber(episodes)} second deaths. Watch`
      : `${teamName}: ${formatNumber(takes)} of ${formatNumber(episodes)} second deaths cost Baron. Watch their cases`,
    smallSample: episodes < 30,
  };
}

export function episodeOutcomeLines(own, all) {
  const teamEpisodes = Number(own?.episodes) || 0;
  const allEpisodes = Number(all?.episodes) || 0;
  const lines = (label, key) => {
    const teamTakes = Number(own?.[key]) || 0;
    const allTakes = Number(all?.[key]) || 0;
    const teamCount = `${formatNumber(teamTakes)} of ${formatNumber(teamEpisodes)}`;
    const allRate = allEpisodes ? Math.round(allTakes / allEpisodes * 100) : 0;
    return [
      `${label}: ${teamCount}`,
      `All teams: ${formatNumber(allTakes)} of ${formatNumber(allEpisodes)}, ${allRate}%`,
    ];
  };
  return [
    ...lines("They took Baron", "opponent_takes"),
    ...lines("You took it", "leader_takes"),
  ];
}

export function proofHeadlineLines(index = {}) {
  const episodes = index.lessons?.episodes || {};
  const groups = episodes.by_group || {};
  const second = groups.second || {};
  const noSecondGroups = [groups.alone || {}, groups.traded || {}];
  const requiredNumbers = [
    second.opponent_takes,
    second.episodes,
    ...noSecondGroups.flatMap((group) => [group.opponent_takes, group.episodes]),
    episodes.adjusted?.ratio,
  ];
  const hasRequiredNumbers = requiredNumbers.every((value) => value !== null && value !== undefined
    && value !== "" && Number.isFinite(Number(value)));
  let firstLine = null;
  if (hasRequiredNumbers) {
    const noSecondTakes = noSecondGroups.reduce((total, group) => total + Number(group.opponent_takes), 0);
    const noSecondEpisodes = noSecondGroups.reduce((total, group) => total + Number(group.episodes), 0);
    const seasons = Object.values(episodes.by_season || {});
    const heldInBothSeasons = seasons.length > 0 && seasons.every((season) => {
      const lower = season?.adjusted?.lower;
      return lower !== null && lower !== undefined && Number.isFinite(Number(lower)) && Number(lower) > 1;
    });
    firstLine = `Held up: after a second death they took Baron in ${formatNumber(second.opponent_takes)} of ${formatNumber(second.episodes)} cases, against ${formatNumber(noSecondTakes)} of ${formatNumber(noSecondEpisodes)} without one. At the same time and lead that is ${Number(episodes.adjusted.ratio).toFixed(1)} times as often${heldInBothSeasons ? ", and it held in both seasons" : ""}.`;
  }
  return [
    ...(firstLine ? [firstLine] : []),
    "Held up in part: lost leads carried over between halves, but most of that link is team strength.",
    "Not shown: how often teams let leads slip, and the kinds of slip.",
  ];
}

export function proofCaseCoverage(index = {}) {
  const totalCases = Number(index.lessons?.episodes?.summary?.episodes) || 0;
  const teams = index.teams || [];
  const listedCases = teams.reduce((total, team) => total + (Number(team.episode_summary?.episodes) || 0), 0);
  const unlistedCases = Math.max(0, totalCases - listedCases);
  const minimumGames = Number(index.minimum_games_led) || 10;
  return `${formatNumber(totalCases)} cases in all; ${formatNumber(listedCases)} belong to the ${formatNumber(teams.length)} teams listed here, ${formatNumber(unlistedCases)} to teams that led in fewer than ${formatNumber(minimumGames)} matches, which are not listed.`;
}

export function episodeDetails(episode) {
  const details = {
    second: "A second player died within 20 seconds.",
    traded: "An opponent also died within 20 seconds.",
    alone: "Nobody else died within 20 seconds.",
  };
  const ending = {
    opponent: "They took Baron.",
    leader: "You took Baron.",
    nobody: "Nobody took Baron in the next minute.",
  };
  const group = details[episode?.group];
  return group && ending[episode?.outcome]
    ? `${group} ${ending[episode.outcome]}`
    : "Episode details are not recorded.";
}

export function episodeTakeLine(item, team, label) {
  const episodes = Number(item?.episodes) || 0;
  const takes = Number(item?.[`${team}_takes`]) || 0;
  const rate = episodes ? Math.round(takes / episodes * 100) : 0;
  return `${label} ${rate}% (${formatNumber(takes)} of ${formatNumber(episodes)}).`;
}

export function prioritizedEpisodeReplays(episodes, limit = 4) {
  const available = (episodes || []).filter((episode) => episode.frames?.length);
  const recent = (items) => recentFirstSlips(items);
  const second = recent(available.filter((episode) => episode.group === "second" && episode.outcome === "opponent")).slice(0, 3);
  const traded = recent(available.filter((episode) => episode.group === "traded" && episode.outcome === "leader")).slice(0, 1);
  const selected = [...second, ...traded];
  const chosen = new Set(selected);
  for (const episode of recent(available)) {
    if (selected.length >= limit) break;
    if (chosen.has(episode)) continue;
    selected.push(episode);
    chosen.add(episode);
  }
  return selected.slice(0, limit);
}

export function episodeOpponentSentence(episode) {
  const teamName = episode?.team_name || "The opponent";
  const opponentName = episode?.opponent_name || "the other team";
  const groupText = episode?.group === "second"
    ? "lost a second player"
    : episode?.group === "traded" ? "traded one player back" : "did not lose another player";
  const taker = episode?.outcome === "leader" ? teamName : episode?.outcome === "opponent" ? opponentName : null;
  return `${teamName} ${groupText}. ${taker ? `${taker} took Baron.` : "Neither team took Baron."}`;
}

export function displayTeamName(teamId, teams) {
  const id = String(teamId ?? "");
  const rows = Array.isArray(teams)
    ? teams
    : Object.entries(teams || {}).map(([team, value]) => ({ team, ...value }));
  const team = rows.find((row) => String(row.team) === id);
  const name = String(team?.name || "").trim();
  return name && name !== id ? name : "Unknown team";
}

export function replayTeamPerspective(teamId, teams, names = {}) {
  const pickedId = String(teamId ?? "");
  const entries = Object.entries(teams || {});
  const picked = teams?.[pickedId];
  const [opponentId, opponent] = entries.find(([id]) => id !== pickedId) || [];
  const pickedSide = picked?.side === "red" ? "red" : "blue";
  const opponentSide = opponent?.side === "red" ? "red" : opponent?.side === "blue"
    ? "blue"
    : pickedSide === "blue" ? "red" : "blue";
  const pickedName = names[pickedId] || displayTeamName(pickedId, teams);
  const resolvedOpponentName = names[opponentId] || displayTeamName(opponentId, teams);
  const opponentName = resolvedOpponentName === "Unknown team" ? "Opponent" : resolvedOpponentName;
  const pickedTeam = {
    id: pickedId,
    name: pickedName === "Unknown team" ? "Picked team" : pickedName,
    side: pickedSide,
    role: "picked",
    marker: "green circles",
  };
  const opponentTeam = {
    id: opponentId,
    name: opponentName,
    side: opponentSide,
    role: "opponent",
    marker: "red diamonds",
  };
  pickedTeam.legend = `${pickedTeam.name} (${pickedTeam.marker}, ${pickedTeam.side} side)`;
  opponentTeam.legend = `${opponentTeam.name} (${opponentTeam.marker}, ${opponentTeam.side} side)`;

  return {
    picked: pickedTeam,
    opponent: opponentTeam,
    bases: {
      blue: pickedSide === "blue" ? "picked" : "opponent",
      red: pickedSide === "red" ? "picked" : "opponent",
    },
    roleFor: (id) => String(id) === pickedId ? "picked" : "opponent",
  };
}

export function replayMarkerLayout(markers, first, last, width) {
  const duration = Math.max(1, Number(last) - Number(first));
  const track = Math.max(1, Number(width) || 1);
  const laneEnds = [];
  return (markers || []).map((marker) => {
    const fraction = Math.max(0, Math.min(1, (Number(marker.at) - Number(first)) / duration));
    const center = fraction * track;
    const labelWidth = Math.min(track, Math.max(34, String(marker.label || "").length * 5.5 + 8));
    const labelCenter = Math.max(labelWidth / 2, Math.min(track - labelWidth / 2, center));
    const start = labelCenter - labelWidth / 2;
    let row = laneEnds.findIndex((end) => start >= end + 4);
    if (row < 0) row = laneEnds.length;
    laneEnds[row] = labelCenter + labelWidth / 2;
    return { ...marker, fraction, labelWidth, labelCenter, row };
  });
}

export function printWithFallback(windowLike, notice, delay = 1000) {
  let receivedBeforePrint = false;
  notice.hidden = true;
  const onBeforePrint = () => {
    receivedBeforePrint = true;
    notice.hidden = true;
    windowLike.clearTimeout(timer);
    windowLike.removeEventListener("beforeprint", onBeforePrint);
  };
  windowLike.addEventListener("beforeprint", onBeforePrint, { once: true });
  const timer = windowLike.setTimeout(() => {
    windowLike.removeEventListener("beforeprint", onBeforePrint);
    if (!receivedBeforePrint) {
      notice.textContent = "Printing is blocked in this window. Open the app in its own tab, or press Ctrl+P (Cmd+P on a Mac).";
      notice.hidden = false;
    }
  }, delay);
  try {
    windowLike.print();
  } catch {
    return;
  }
}

export function replayMarkers(slip) {
  const markers = slip?.markers || {};
  if (markers.first_death !== undefined) {
    const result = [{ at: Number(markers.first_death), label: "1st death" }];
    if (markers.second_death_or_trade !== null && markers.second_death_or_trade !== undefined) {
      result.push({ at: Number(markers.second_death_or_trade), label: slip.group === "traded" ? "trade" : "2nd death" });
    }
    const baronAt = markers.baron_take ?? slip.taken_at;
    if (baronAt !== null && baronAt !== undefined) result.push({ at: Number(baronAt), label: "Baron" });
    return result.filter((marker) => Number.isFinite(marker.at));
  }
  const baronAt = markers.baron_take ?? (slip.kind === "baron-down" ? slip.taken_at : null);
  if (baronAt !== null && baronAt !== undefined) return [{ at: Number(baronAt), label: "Baron" }];
  const loss = Number(slip?.lost) > 0
    ? `lost ${formatNumber(slip.lost)} gold`
    : String(slip?.text || "").match(/(?:^|\. )(Lost [^.]+)\./)?.[1] || slipKindLabel(slip?.kind);
  return Number.isFinite(Number(slip?.start)) ? [{ at: Number(slip.start), label: `Slip · ${loss}` }] : [];
}

export function proofLedLossAnswer(sensitivity) {
  if (sensitivity?.average === null || sensitivity?.average === undefined) {
    return "There is no estimate for the link between lost leads across match halves.";
  }
  const average = Number(sensitivity?.average);
  if (!Number.isFinite(average)) return "There is no estimate for the link between lost leads across match halves.";
  const lowValue = sensitivity?.middle_95?.low;
  const highValue = sensitivity?.middle_95?.high;
  if (lowValue === null || lowValue === undefined || highValue === null || highValue === undefined) {
    return `The link averaged ${average.toFixed(2)}, but its split range has no estimate.`;
  }
  const low = Number(lowValue);
  const high = Number(highValue);
  if (!Number.isFinite(low) || !Number.isFinite(high)) {
    return `The link averaged ${average.toFixed(2)}, but its split range has no estimate.`;
  }
  if (low <= 0 && high >= 0) {
    return `Not from this data. The middle 95% of split results includes zero (${low.toFixed(2)} to ${high.toFixed(2)}); the link averaged ${average.toFixed(2)}.`;
  }
  if (low > 0) {
    return `Partly. Teams that lost more leads in one half of their matches tended to in the other: the link averaged ${average.toFixed(2)}. Most of that is team strength (see below).`;
  }
  return `No. Teams that lost more leads in one half of their matches tended to lose fewer in the other: the link averaged ${average.toFixed(2)}.`;
}

export function mapPoint(x, y) {
  return {
    x: 28 + (Number(x) - 300) / (16000 - 300) * 584,
    y: 612 - (Number(y) - 200) / (16000 - 200) * 584,
  };
}

export function towerPositions() {
  const sides = {
    blue: {
      top: [[10, 104], [15, 67], [12, 43]],
      mid: [[58, 64], [50, 48], [37, 37]],
      bot: [[105, 10], [69, 15], [43, 13]],
      base: [[17, 23], [22, 18]],
    },
    red: {
      top: [[43, 139], [79, 134], [105, 136]],
      mid: [[90, 85], [98, 101], [111, 112]],
      bot: [[139, 45], [133, 82], [136, 106]],
      base: [[126, 131], [131, 126]],
    },
  };
  return Object.entries(sides).flatMap(([side, lanes]) => Object.entries(lanes).flatMap(([lane, positions]) =>
    positions.map(([x, y], index) => {
      const feed = { x: x * 100, y: y * 100 };
      return {
        id: `${side}-turret-${lane}-${index + 1}`,
        feed,
        ...mapPoint(feed.x, feed.y),
      };
    }),
  ));
}

export function visibleTowerIds(towers, events, second) {
  const fallen = new Set((events || [])
    .filter((event) => event.kind === "tower" && Number(event.t) <= second)
    .map((event) => event.tower));
  return (towers || []).map((tower) => typeof tower === "string" ? tower : tower.id).filter((id) => !fallen.has(id));
}

export function separatePoints(points, minimumDistance = 48) {
  const locations = points || [];
  const offsets = [[0, 0]];
  for (let ring = 1; ring <= locations.length + 1; ring += 1) {
    offsets.push([ring * minimumDistance, 0], [0, ring * minimumDistance], [-ring * minimumDistance, 0], [0, -ring * minimumDistance]);
    for (let x = -ring; x <= ring; x += 1) {
      for (let y = -ring; y <= ring; y += 1) {
        if (Math.max(Math.abs(x), Math.abs(y)) === ring) offsets.push([x * minimumDistance, y * minimumDistance]);
      }
    }
  }
  const placed = [];
  return locations.map((point) => {
    if (!Number.isFinite(point?.x) || !Number.isFinite(point?.y)) return { ...point };
    let result = { ...point };
    for (const [offsetX, offsetY] of offsets) {
      const candidate = { ...point, x: point.x + offsetX, y: point.y + offsetY };
      if (placed.every((other) => Math.hypot(candidate.x - other.x, candidate.y - other.y) >= minimumDistance)) {
        result = candidate;
        break;
      }
    }
    placed.push(result);
    return result;
  });
}

export function assignPlayerInitials(players) {
  const used = new Set();
  const assigned = {};
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
  for (const [playerId, player] of Object.entries(players || {})) {
    const letters = String(player.champion || player.name || "?").toUpperCase().replace(/[^A-Z0-9]/g, "");
    const first = letters[0] || "?";
    const candidates = [...letters.slice(1)].map((letter) => `${first}${letter}`);
    candidates.push(...alphabet.split("").map((letter) => `${first}${letter}`));
    assigned[playerId] = candidates.find((candidate) => !used.has(candidate)) || `${first}?`;
    used.add(assigned[playerId]);
  }
  return assigned;
}

export function lessonKindsByLossShare(outcomes = {}) {
  return PRACTICE_KINDS.map((kind, order) => {
    const item = outcomes[kind] || {};
    const games = Number(item.games) || 0;
    const lost = Number(item.games_lost) || 0;
    return { kind, share: games ? lost / games : 0, order };
  }).sort((left, right) => right.share - left.share || left.order - right.order)
    .map((item) => item.kind);
}

export function practiceLeagueSentence(kind, outcomes = {}) {
  const phrases = {
    fight: "a lost fight",
    "caught-objective": "a catch just before an objective",
    caught: "a catch somewhere else",
    objective: "an objective loss",
    map: "lost map ground",
  };
  const item = outcomes[kind] || {};
  const games = Number(item.games) || 0;
  if (!games) return "There are no league-wide results for this kind yet.";
  const share = Math.round((Number(item.games_lost) || 0) / games * 100);
  return `League-wide, teams went on to lose ${share}% of games with ${phrases[kind] || "this kind of slip"}.`;
}

export function practiceSlipReplays(slips, namedKind, limit = 3) {
  const maximum = Math.max(0, Math.floor(Number(limit) || 0));
  return [...(slips || [])]
    .filter((slip) => slip.kind === namedKind && slip.frames?.length)
    .sort((left, right) => (Number(right.lost) || 0) - (Number(left.lost) || 0))
    .slice(0, maximum);
}

export function practiceSlipReplayNote(replayCount) {
  const count = Math.max(0, Math.floor(Number(replayCount) || 0));
  if (!count) return "No replay of this kind in this demo";
  return `${formatNumber(count)} of these ${count === 1 ? "has" : "have"} a replay in this demo.`;
}

export function recentOpponent(opponents, recentMatches) {
  const available = opponents || [];
  const matches = [...(recentMatches || [])].sort((left, right) =>
    String(right.date || "").localeCompare(String(left.date || ""))
      || (Number(right.game) || 0) - (Number(left.game) || 0)
      || (Number(right.start) || 0) - (Number(left.start) || 0));
  for (const match of matches) {
    const name = String(match.opponent || "").trim().toLocaleLowerCase();
    if (!name) continue;
    const opponent = available.find((team) => String(team.name || "").trim().toLocaleLowerCase() === name);
    if (opponent) return opponent;
  }
  return available[0] || null;
}

export function recentFirstSlips(slips) {
  return [...(slips || [])].sort((left, right) =>
    String(right.date || "").localeCompare(String(left.date || ""))
      || (Number(right.game) || 0) - (Number(left.game) || 0)
      || (Number(right.start) || 0) - (Number(left.start) || 0));
}

export function orderedEpisodeCases(episodes) {
  const available = episodes || [];
  const secondLosses = available.filter((episode) => episode.group === "second" && episode.outcome === "opponent");
  const tradedWins = available.filter((episode) => episode.group === "traded" && episode.outcome === "leader");
  const selected = new Set([...secondLosses, ...tradedWins]);
  const rest = available.filter((episode) => !selected.has(episode));
  return [...recentFirstSlips(secondLosses), ...recentFirstSlips(tradedWins), ...recentFirstSlips(rest)];
}

export function replayFirstSlips(slips) {
  return [...(slips || [])].sort((left, right) =>
    Number(Boolean(right.frames?.length)) - Number(Boolean(left.frames?.length))
      || String(right.date || "").localeCompare(String(left.date || ""))
      || (Number(right.game) || 0) - (Number(left.game) || 0)
      || (Number(right.start) || 0) - (Number(left.start) || 0));
}

export function interpolateReplayFrame(frames, time) {
  const rows = frames || [];
  if (!rows.length) return null;
  const currentTime = Math.max(Number(rows[0].t) || 0, Math.min(Number(time) || 0, Number(rows.at(-1).t) || 0));
  let leftIndex = 0;
  while (leftIndex + 1 < rows.length && Number(rows[leftIndex + 1].t) <= currentTime) leftIndex += 1;
  const left = rows[leftIndex];
  const right = rows[Math.min(leftIndex + 1, rows.length - 1)];
  const duration = Number(right.t) - Number(left.t);
  const fraction = duration > 0 ? Math.max(0, Math.min(1, (currentTime - Number(left.t)) / duration)) : 0;
  const players = {};
  for (const [id, position] of Object.entries(left.players || {})) {
    const next = right.players?.[id];
    players[id] = {
      ...position,
      ...(Number.isFinite(position?.x) && Number.isFinite(next?.x) ? { x: position.x + (next.x - position.x) * fraction } : {}),
      ...(Number.isFinite(position?.y) && Number.isFinite(next?.y) ? { y: position.y + (next.y - position.y) * fraction } : {}),
    };
  }
  const gold = {};
  for (const id of new Set([...Object.keys(left.gold || {}), ...Object.keys(right.gold || {})])) {
    const value = left.gold?.[id];
    const next = right.gold?.[id];
    gold[id] = Number.isFinite(value) && Number.isFinite(next) ? value + (next - value) * fraction : value ?? next;
  }
  return { ...left, t: currentTime, players, gold };
}

export function practiceRecommendation(slips, kindOutcomes = {}) {
  const allSlips = slips || [];
  const totals = new Map();
  for (const slip of allSlips) {
    const kind = slip.kind || "unknown";
    const total = totals.get(kind) || { kind, count: 0, gold: 0 };
    total.count += 1;
    total.gold += Number(slip.lost) || 0;
    totals.set(kind, total);
  }
  const kinds = [...totals.values()].map((item) => ({
    ...item,
    games_lost: Number(kindOutcomes[item.kind]?.games_lost) || 0,
  })).sort((left, right) => {
    const leftOrder = PRACTICE_KINDS.indexOf(left.kind);
    const rightOrder = PRACTICE_KINDS.indexOf(right.kind);
    return (leftOrder < 0 ? PRACTICE_KINDS.length : leftOrder)
      - (rightOrder < 0 ? PRACTICE_KINDS.length : rightOrder);
  });
  if (!kinds.length) return { enough: false, count: 0, kinds };
  const chosen = [...kinds].sort((left, right) => {
    const leftOrder = PRACTICE_KINDS.indexOf(left.kind);
    const rightOrder = PRACTICE_KINDS.indexOf(right.kind);
    return right.games_lost - left.games_lost || right.gold - left.gold
      || (leftOrder < 0 ? PRACTICE_KINDS.length : leftOrder)
      - (rightOrder < 0 ? PRACTICE_KINDS.length : rightOrder);
  })[0];
  return {
    enough: true,
    count: allSlips.length,
    ...chosen,
    kinds,
    examples: allSlips
      .filter((slip) => (slip.kind || "unknown") === chosen.kind)
      .sort((left, right) => (Number(right.lost) || 0) - (Number(left.lost) || 0))
      .slice(0, 3),
  };
}

export function slipPeriodIndex(seconds) {
  const time = Number(seconds);
  if (!Number.isFinite(time) || time < 12 * 60) return -1;
  if (time < 20 * 60) return 0;
  if (time < 25 * 60) return 1;
  if (time < 30 * 60) return 2;
  return 3;
}

export function periodRate(period) {
  const minutes = Number(period?.lead_minutes) || 0;
  if (minutes < 20) return null;
  return (Number(period?.slips) || 0) * 10 / minutes;
}

export function opponentSentence(opponent, league) {
  const name = opponent?.name || "your opponent";
  const opponentLost = Number(opponent?.led_lost) || 0;
  const opponentLed = Number(opponent?.games_led) || 0;
  const leagueLost = Number(league?.led_lost) || 0;
  const leagueLed = Number(league?.games_led) || 0;
  return `${name} led ${formatNumber(opponentLed)} ${opponentLed === 1 ? "game" : "games"} and lost ${formatNumber(opponentLost)}. League: ${formatNumber(leagueLost)} of ${formatNumber(leagueLed)}. We could not show that how often a team slips carries over to later matches.`;
}

export function addressFor(page, teamId, opponentId = null, slip = null) {
  const team = encodeURIComponent(String(teamId ?? ""));
  let address;
  if (["proof", "lessons", "practice", "built"].includes(page)) address = `#${page}/${team}`;
  if (page === "opponent") {
    address = `#opponent/${team}${opponentId === null ? "" : `/${encodeURIComponent(String(opponentId))}`}`;
  }
  if (page === "slips") address = `#slips/${team}`;
  if (slip && page === "slips") {
    const query = new URLSearchParams();
    if (slip.kind) query.set("kind", slip.kind);
    if (slip.gameId) query.set("game_id", slip.gameId);
    if (slip.start !== undefined && slip.start !== null) query.set("start", slip.start);
    if (query.toString()) address += `?${query}`;
  }
  return address || `#lessons/${team}`;
}

export function parseAddress(hash) {
  const [path, queryText = ""] = String(hash || "").replace(/^#/, "").split("?", 2);
  const [pageName, ...parts] = path.split("/");
  const page = ["lessons", "slips", "practice", "opponent", "proof", "built"].includes(pageName) ? pageName : "lessons";
  const decode = (value) => {
    try {
      return value ? decodeURIComponent(value) : null;
    } catch {
      return null;
    }
  };
  const query = new URLSearchParams(queryText);
  const start = Number(query.get("start"));
  return {
    page,
    team: decode(parts[0]),
    opponent: page === "opponent" ? decode(parts[1]) : null,
    kind: query.get("kind"),
    gameId: query.get("game_id"),
    start: Number.isFinite(start) && query.has("start") ? start : null,
  };
}

export function resolveAddress(hash, teams, currentTeamId = null) {
  const route = parseAddress(hash);
  const available = teams || [];
  const team = available.find((row) => String(row.team) === String(route.team))
    || available.find((row) => String(row.team) === String(currentTeamId))
    || defaultTeam(available);
  if (!team) return { page: route.page, team: null, opponent: null, canonical: "#lessons" };

  const opponents = available.filter((row) => String(row.team) !== String(team.team));
  const opponent = route.page === "opponent" && route.opponent
    ? opponents.find((row) => String(row.team) === String(route.opponent)) || opponents[0] || null
    : null;
  return {
    page: route.page,
    team,
    opponent,
    kind: route.kind,
    gameId: route.gameId,
    start: route.start,
    canonical: addressFor(route.page, team.team, opponent?.team ?? null, {
      kind: route.kind,
      gameId: route.gameId,
      start: route.start,
    }),
  };
}

export function isReplayShortcutTarget(target) {
  if (!target || target.isContentEditable) return false;
  const tag = String(target.tagName || "").toLowerCase();
  if (["button", "a", "input", "select", "textarea", "summary"].includes(tag)) return false;
  return !target.closest?.("button, a[href], input, select, textarea, summary, [role='button'], [contenteditable='true']");
}

export function isLatestRequest(requestId, latestRequestId) {
  return requestId === latestRequestId;
}

export function replayCaption(events, frameTime, players = {}, teams = {}) {
  const captions = (events || []).map((event) => {
    const time = formatTime(event.t ?? frameTime);
    const teamName = displayTeamName(event.team, teams);
    if (event.kind === "kill") {
      return `${time} ${players[event.killer]?.name || "A player"} takes down ${players[event.victim]?.name || "an opponent"}`;
    }
    const objectives = {
      baron: "Baron",
      dragon: "Dragon",
      elder: "Elder dragon",
      atakhan: "Atakhan",
      herald: "Rift Herald",
    };
    if (objectives[event.kind]) return `${time} ${teamName} takes ${objectives[event.kind]}`;
    if (event.kind === "tower") return `${time} ${teamName} takes a tower`;
    return `${time} ${teamName} makes a play`;
  });
  return captions.join(" · ");
}

export function aliveHeadcountCaption(frame, players = {}, teams = {}, firstTeamId = null) {
  const teamEntries = Object.entries(teams || {}).sort(([leftId], [rightId]) => {
    if (firstTeamId === null || firstTeamId === undefined) return 0;
    return Number(String(rightId) === String(firstTeamId)) - Number(String(leftId) === String(firstTeamId));
  });
  return teamEntries.map(([teamId]) => {
    const roster = Object.entries(players || {}).filter(([, player]) => String(player.team) === String(teamId));
    const alive = roster.filter(([playerId]) => frame?.players?.[playerId]?.alive === true).length;
    return `${displayTeamName(teamId, teams)} ${alive} alive`;
  }).join(", ");
}

export function linePath(points) {
  const segments = [];
  let segment = [];
  for (const point of points || []) {
    if (point) segment.push(point);
    else if (segment.length) {
      segments.push(segment);
      segment = [];
    }
  }
  if (segment.length) segments.push(segment);
  return segments.map((items) => items.map(([x, y], index) => `${index ? "L" : "M"} ${x},${y}`).join(" ")).join(" ");
}

export function describeMapPlayers(frame, players = {}, teams = {}, studiedTeam = null) {
  const descriptions = Object.entries(frame?.players || {}).flatMap(([playerId, position]) => {
    const player = players[playerId];
    if (!player) return [];
    const teamId = String(player.team ?? "");
    const teamName = displayTeamName(teamId, teams);
    const status = position?.alive === false ? "dead" : position?.alive === true ? "alive" : "status unknown";
    const studied = teamId === String(studiedTeam) ? ", team being studied" : "";
    return [`${player.name || player.champion || "Player"}, ${teamName}${studied}, ${status}`];
  });
  return descriptions.length ? `${descriptions.join(". ")}.` : "No player positions were recorded for this moment.";
}

export function slipKindLabel(kind) {
  const labels = {
    fight: "Lost a fight",
    "caught-objective": "Caught, then lost an objective",
    objective: "Gave up an objective",
    caught: "Other catches",
    map: "Lost map ground",
    "baron-down": "Baron, a player down",
  };
  return labels[kind] || String(kind || "unknown").replaceAll("-", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function slipListTitle(kind) {
  return kind === "one-down" ? "Cases" : "Slip list";
}

export function defaultTeam(teams) {
  return (teams || []).find((team) => team.name?.toLowerCase() === "cloud9 kia") || (teams || [])[0] || null;
}

export function summarySentence(team) {
  const name = team?.name || "This team";
  const led = Number(team?.games_led) || 0;
  const lost = Number(team?.led_lost) || 0;
  const slips = Number(team?.slips) || 0;

  if (led === 0 && slips === 0) return `${name} did not lead any games. No leads slipped.`;
  const games = `${formatNumber(led)} ${led === 1 ? "game" : "games"}`;
  const outcome = `${name} led ${games} and lost ${formatNumber(lost)} of them.`;
  if (slips === 0) return `${outcome} No leads slipped.`;
  return outcome;
}

export function filterSlips(slips, kind = "all", lostGamesOnly = false) {
  return (slips || []).filter((slip) => {
    if (kind === "has-replay" && !slip.frames?.length) return false;
    if (kind !== "all" && kind !== "has-replay" && slip.kind !== kind) return false;
    if (lostGamesOnly && slip.won !== false) return false;
    return true;
  });
}

export function ledGameBuckets(team) {
  const byOutcome = team?.led_games_by_slips || {};
  return ["0", "1", "2+"].map((bucket) => ({
    bucket,
    count: Number(byOutcome.won?.[bucket] || 0) + Number(byOutcome.lost?.[bucket] || 0),
    won: Number(byOutcome.won?.[bucket] || 0),
    lost: Number(byOutcome.lost?.[bucket] || 0),
  }));
}
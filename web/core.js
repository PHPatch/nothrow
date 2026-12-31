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

export function practiceRecommendation(slips) {
  const allSlips = slips || [];
  const totals = new Map();
  for (const slip of allSlips) {
    const kind = slip.kind || "unknown";
    const total = totals.get(kind) || { kind, count: 0, gold: 0 };
    total.count += 1;
    total.gold += Number(slip.lost) || 0;
    totals.set(kind, total);
  }
  const kinds = [...totals.values()].sort((left, right) => {
    const leftOrder = PRACTICE_KINDS.indexOf(left.kind);
    const rightOrder = PRACTICE_KINDS.indexOf(right.kind);
    return (leftOrder < 0 ? PRACTICE_KINDS.length : leftOrder)
      - (rightOrder < 0 ? PRACTICE_KINDS.length : rightOrder);
  });
  if (allSlips.length < 5) return { enough: false, count: allSlips.length, kinds };
  const chosen = [...kinds].sort((left, right) => {
    const leftOrder = PRACTICE_KINDS.indexOf(left.kind);
    const rightOrder = PRACTICE_KINDS.indexOf(right.kind);
    return right.gold - left.gold || right.count - left.count
      || (leftOrder < 0 ? PRACTICE_KINDS.length : leftOrder)
      - (rightOrder < 0 ? PRACTICE_KINDS.length : rightOrder);
  })[0];
  return {
    enough: true,
    count: allSlips.length,
    ...chosen,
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
  const sentence = `If you fall behind ${name}, keep playing: it lost ${formatNumber(opponentLost)} of ${formatNumber(opponentLed)} games it led. League: ${formatNumber(leagueLost)} of ${formatNumber(leagueLed)}.`;
  const opponentRate = Number(opponent?.rate) || 0;
  const leagueRate = Number(league?.rate) || 0;
  return opponentRate < leagueRate
    ? `${sentence} A comeback is less likely than usual against ${name}.`
    : sentence;
}

export function addressFor(page, teamId, opponentId = null) {
  const team = encodeURIComponent(String(teamId ?? ""));
  if (page === "proof") return `#proof/${team}`;
  if (page === "opponent") {
    return `#opponent/${team}${opponentId === null ? "" : `/${encodeURIComponent(String(opponentId))}`}`;
  }
  return `#${page === "practice" ? "practice" : "slips"}/${team}`;
}

export function parseAddress(hash) {
  const [pageName, ...parts] = String(hash || "").replace(/^#/, "").split("/");
  const page = ["slips", "practice", "opponent", "proof"].includes(pageName) ? pageName : "slips";
  const decode = (value) => {
    try {
      return value ? decodeURIComponent(value) : null;
    } catch {
      return null;
    }
  };
  return { page, team: decode(parts[0]), opponent: page === "opponent" ? decode(parts[1]) : null };
}

export function resolveAddress(hash, teams, currentTeamId = null) {
  const route = parseAddress(hash);
  const available = teams || [];
  const team = available.find((row) => String(row.team) === String(route.team))
    || available.find((row) => String(row.team) === String(currentTeamId))
    || defaultTeam(available);
  if (!team) return { page: route.page, team: null, opponent: null, canonical: "#slips" };

  const opponents = available.filter((row) => String(row.team) !== String(team.team));
  const opponent = route.page === "opponent"
    ? opponents.find((row) => String(row.team) === String(route.opponent)) || opponents[0] || null
    : null;
  return {
    page: route.page,
    team,
    opponent,
    canonical: addressFor(route.page, team.team, opponent?.team ?? null),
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
    const teamName = teams[String(event.team)]?.name || "A team";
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
    const teamName = teams[teamId]?.name || teamId || "Unknown team";
    const status = position?.alive === false ? "dead" : position?.alive === true ? "alive" : "status unknown";
    const studied = teamId === String(studiedTeam) ? ", team being studied" : "";
    return [`${player.name || player.champion || "Player"}, ${teamName}${studied}, ${status}`];
  });
  return descriptions.length ? `${descriptions.join(". ")}.` : "No player positions were recorded for this moment.";
}

export function slipKindLabel(kind) {
  const labels = {
    fight: "Fight",
    "caught-objective": "Caught before an objective",
    caught: "Caught out",
    objective: "Objective loss",
    map: "Map pressure",
  };
  return labels[kind] || String(kind || "unknown").replaceAll("-", " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}

export function defaultTeam(teams) {
  return (teams || []).find((team) => team.name?.toLowerCase() === "cloud9 kia") || (teams || [])[0] || null;
}

export function summarySentence(team) {
  const name = team?.name || "This team";
  const led = Number(team?.games_led) || 0;
  const lost = Number(team?.led_lost) || 0;
  const slips = Number(team?.slips) || 0;
  const minutes = Number(team?.lead_minutes) || 0;

  if (led === 0 && slips === 0) return `${name} did not lead any games. No leads slipped.`;
  const games = `${formatNumber(led)} ${led === 1 ? "game" : "games"}`;
  const outcome = `${name} led ${games} and lost ${formatNumber(lost)} of them.`;
  if (slips === 0) return `${outcome} No leads slipped.`;
  if (minutes > 0) {
    const interval = Math.max(1, Math.round(minutes / slips));
    return `${outcome} A lead slipped once every ${formatNumber(interval)} ${interval === 1 ? "minute" : "minutes"}.`;
  }
  return `${outcome} ${formatNumber(slips)} ${slips === 1 ? "slip" : "slips"} recorded.`;
}

export function filterSlips(slips, kind = "all", lostGamesOnly = false) {
  return (slips || []).filter((slip) => {
    if (kind !== "all" && slip.kind !== kind) return false;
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
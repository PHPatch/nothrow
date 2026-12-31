const PRACTICE_KINDS = ["fight", "caught-objective", "caught", "objective", "map"];

export function formatTime(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value)) return "0:00";
  const whole = Math.max(0, Math.floor(value));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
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
  const sentence = `If you fall behind ${name}, keep playing: it lost ${opponentLost} of ${opponentLed} games it led. League: ${leagueLost} of ${leagueLed}.`;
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
  const games = `${led} ${led === 1 ? "game" : "games"}`;
  const outcome = `${name} led ${games} and lost ${lost} of them.`;
  if (slips === 0) return `${outcome} No leads slipped.`;
  if (minutes > 0) {
    const interval = Math.max(1, Math.round(minutes / slips));
    return `${outcome} A lead slipped once every ${interval} ${interval === 1 ? "minute" : "minutes"}.`;
  }
  return `${outcome} ${slips} ${slips === 1 ? "slip" : "slips"} recorded.`;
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
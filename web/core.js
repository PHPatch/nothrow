export function formatTime(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value)) return "0:00";
  const whole = Math.max(0, Math.floor(value));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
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
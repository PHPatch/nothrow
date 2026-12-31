import random
from bisect import bisect_right
from collections import defaultdict

from .slips import lead_at


BARON_RESPAWN = 6 * 60
BARON_INTERVAL = 30
BARON_WINDOW = 90
HEADCOUNTS = ("5v5", "4v5", "5v4")
TIME_BANDS = ((0, 25 * 60, "before 25"), (25 * 60, 30 * 60, "25 to 30"), (30 * 60, None, "30 on"))
LEAD_BANDS = ((2000, 4000, "2,000-3,999"), (4000, 7000, "4,000-6,999"), (7000, None, "7,000 on"))


def _season(game):
    value = game.get("date") or game.get("season") or game.get("year")
    try:
        return int(str(value)[:4])
    except (TypeError, ValueError):
        return 2025


def _baron_spawn(game):
    return (20 if _season(game) >= 2026 else 25) * 60


def _game_key(game, index):
    value = game.get("game_id")
    return str(value) if value is not None else f"__game_{index}"


def _rosters(game):
    rosters = {str(team): [] for team in game.get("teams", {})}
    for player_id, player in game.get("players", {}).items():
        team = str(player.get("team"))
        if team in rosters:
            rosters[team].append(str(player_id))
    return rosters


def _alive_state_data(game):
    position_rows = defaultdict(list)
    life_rows = defaultdict(list)
    events = sorted(game.get("events", []), key=lambda event: event.get("t", -1))
    kills = defaultdict(list)
    for event in events:
        if event.get("kind") == "kill" and event.get("victim") is not None:
            kills[str(event["victim"])].append(event.get("t", -1))
    for row in game.get("pos", []):
        if len(row) >= 5:
            player_id = str(row[1])
            alive = bool(row[4])
            kill_times = kills.get(player_id, [])
            kill_index = bisect_right(kill_times, row[0]) - 1
            if alive and kill_index >= 0 and row[0] <= kill_times[kill_index] + 3:
                alive = False
            position_rows[player_id].append((row[0], alive))
    for event in events:
        if event.get("kind") == "kill" and event.get("victim") is not None:
            life_rows[str(event["victim"])].append((event.get("t", -1), False))
        elif event.get("kind") == "respawn" and event.get("player") is not None:
            player_id = str(event["player"])
            kill_times = kills.get(player_id, [])
            kill_index = bisect_right(kill_times, event.get("t", -1)) - 1
            if kill_index < 0 or event.get("t", -1) > kill_times[kill_index] + 3:
                life_rows[player_id].append((event.get("t", -1), True))
    positions = {}
    transitions = {}
    for player_id, rows in position_rows.items():
        rows.sort(key=lambda row: row[0])
        positions[player_id] = ([row[0] for row in rows], [row[1] for row in rows])
    for player_id, rows in life_rows.items():
        rows.sort(key=lambda row: row[0])
        transitions[player_id] = ([row[0] for row in rows], [row[1] for row in rows])
    return positions, transitions


def _alive_at(team, second, rosters, positions, transitions):
    tracked = rosters.get(str(team), [])
    if len(tracked) != 5:
        return None
    alive = 0
    for player_id in tracked:
        sample_times, sample_states = positions.get(player_id, ([], []))
        sample_index = bisect_right(sample_times, second) - 1
        if sample_index < 0:
            return None
        sampled_at = sample_times[sample_index]
        is_alive = sample_states[sample_index]
        transition_times, transition_states = transitions.get(player_id, ([], []))
        transition_index = bisect_right(transition_times, second) - 1
        if transition_index >= 0 and transition_times[transition_index] >= sampled_at:
            is_alive = transition_states[transition_index]
        alive += int(is_alive)
    return alive


def _baron_events(game):
    return sorted(
        (event for event in game.get("events", []) if event.get("kind") == "baron"),
        key=lambda event: event.get("t", -1),
    )


def _baron_moment_times(spawn, length, baron_events):
    last_moment = length - BARON_WINDOW
    next_spawn = spawn
    for event in baron_events:
        killed_at = event.get("t", -1)
        if killed_at < next_spawn:
            continue
        if next_spawn <= last_moment:
            yield from range(next_spawn, min(killed_at, last_moment + 1), BARON_INTERVAL)
        next_spawn = killed_at + BARON_RESPAWN
        if next_spawn > last_moment:
            return
    if next_spawn <= last_moment:
        yield from range(next_spawn, last_moment + 1, BARON_INTERVAL)


def _outcome(second, leader, baron_events):
    for event in baron_events:
        if second < event.get("t", -1) <= second + BARON_WINDOW:
            return ("leader" if str(event.get("team")) == str(leader) else "opponent"), event["t"]
    return "nobody", None


def baron_moments(games):
    """Return 30-second forward-looking snapshots whenever Baron is up and a team leads."""
    moments = []
    for game_index, game in enumerate(games):
        length = int(game.get("length", 0) or 0)
        spawn = _baron_spawn(game)
        if length < spawn + BARON_WINDOW:
            continue
        teams = game.get("teams", {})
        rosters = _rosters(game)
        if len(teams) != 2 or any(len(rosters.get(str(team), [])) != 5 for team in teams):
            continue
        baron_events = _baron_events(game)
        positions, transitions = _alive_state_data(game)
        team_ids = list(teams)
        for second in _baron_moment_times(spawn, length, baron_events):
            leads = [(team, lead_at(game, team, second)) for team in team_ids]
            leader, lead = max(leads, key=lambda item: item[1])
            if lead < 2000:
                continue
            opponent = next(team for team in team_ids if str(team) != str(leader))
            alive_for = _alive_at(leader, second, rosters, positions, transitions)
            alive_against = _alive_at(opponent, second, rosters, positions, transitions)
            if alive_for is None or alive_against is None:
                continue
            outcome, taken_at = _outcome(second, leader, baron_events)
            moments.append({
                "game_id": _game_key(game, game_index),
                "season": _season(game),
                "team": str(leader),
                "team_name": teams[leader].get("name") or str(leader),
                "opponent": str(opponent),
                "t": second,
                "minute": second / 60,
                "lead": lead,
                "alive_for": alive_for,
                "alive_against": alive_against,
                "headcount": f"{alive_for}v{alive_against}",
                "outcome": outcome,
                "taken_at": taken_at,
            })
    return moments


def _empty_headcount():
    return {
        "moments": 0,
        "games": 0,
        "opponent_takes": 0,
        "opponent_barons": 0,
        "leader_takes": 0,
        "leader_barons": 0,
        "nobody": 0,
        "opponent_rate": 0,
        "leader_rate": 0,
    }


def _headcount_summary(moments):
    result = {headcount: _empty_headcount() for headcount in HEADCOUNTS}
    for headcount in HEADCOUNTS:
        rows = [moment for moment in moments if moment["headcount"] == headcount]
        summary = result[headcount]
        summary["moments"] = len(rows)
        summary["games"] = len({row["game_id"] for row in rows})
        summary["opponent_barons"] = len({
            (row["game_id"], row["taken_at"])
            for row in rows
            if row["outcome"] == "opponent"
        })
        summary["leader_barons"] = len({
            (row["game_id"], row["taken_at"])
            for row in rows
            if row["outcome"] == "leader"
        })
        for row in rows:
            key = {"opponent": "opponent_takes", "leader": "leader_takes", "nobody": "nobody"}[row["outcome"]]
            summary[key] += 1
        if rows:
            summary["opponent_rate"] = summary["opponent_takes"] / len(rows)
            summary["leader_rate"] = summary["leader_takes"] / len(rows)
    return result


def _stratum(moment):
    for start, end, time_label in TIME_BANDS:
        if moment["t"] >= start and (end is None or moment["t"] < end):
            break
    for start, end, lead_label in LEAD_BANDS:
        if moment["lead"] >= start and (end is None or moment["lead"] < end):
            break
    return time_label, lead_label


def _mh_risk_ratio(game_counts):
    numerator = 0.0
    denominator = 0.0
    for counts in game_counts.values():
        a = counts["4v5_opponent"]
        n1 = a + counts["4v5_other"]
        b = counts["5v5_opponent"]
        n0 = b + counts["5v5_other"]
        total = n1 + n0
        if not total:
            continue
        numerator += a * n0 / total
        denominator += b * n1 / total
    if not denominator:
        return None
    return numerator / denominator


def _ratio_counts(moments):
    result = defaultdict(lambda: {"4v5_opponent": 0, "4v5_other": 0, "5v5_opponent": 0, "5v5_other": 0})
    for moment in moments:
        headcount = moment["headcount"]
        if headcount not in {"4v5", "5v5"}:
            continue
        values = result[_stratum(moment)]
        values[f"{headcount}_{'opponent' if moment['outcome'] == 'opponent' else 'other'}"] += 1
    return {f"{time_band} | {lead_band}": values for (time_band, lead_band), values in result.items()}


def _adjusted_ratio(moments, bootstrap_resamples, seed):
    per_game = defaultdict(lambda: defaultdict(lambda: {"4v5_opponent": 0, "4v5_other": 0, "5v5_opponent": 0, "5v5_other": 0}))
    for moment in moments:
        if moment["headcount"] not in {"4v5", "5v5"}:
            continue
        key = _stratum(moment)
        outcome = "opponent" if moment["outcome"] == "opponent" else "other"
        per_game[moment["game_id"]][key][f"{moment['headcount']}_{outcome}"] += 1

    counts = defaultdict(lambda: {"4v5_opponent": 0, "4v5_other": 0, "5v5_opponent": 0, "5v5_other": 0})
    for game_counts in per_game.values():
        for stratum, values in game_counts.items():
            for key, value in values.items():
                counts[stratum][key] += value
    ratio = _mh_risk_ratio(counts)
    estimates = []
    game_items = list(per_game.values())
    randomizer = random.Random(seed)
    if ratio is not None and len(game_items) > 1:
        for _ in range(bootstrap_resamples):
            resampled = defaultdict(lambda: {"4v5_opponent": 0, "4v5_other": 0, "5v5_opponent": 0, "5v5_other": 0})
            for _ in game_items:
                sampled = game_items[randomizer.randrange(len(game_items))]
                for stratum, values in sampled.items():
                    for key, value in values.items():
                        resampled[stratum][key] += value
            estimate = _mh_risk_ratio(resampled)
            if estimate is not None:
                estimates.append(estimate)
    estimates.sort()
    return {
        "ratio": ratio,
        "lower": _percentile(estimates, 0.025),
        "upper": _percentile(estimates, 0.975),
        "resamples": bootstrap_resamples,
        "successful_resamples": len(estimates),
        "seed": seed,
        "games": len(per_game),
        "strata": _ratio_counts(moments),
    }


def _percentile(values, fraction):
    if not values:
        return None
    position = fraction * (len(values) - 1)
    low = int(position)
    high = min(low + 1, len(values) - 1)
    remainder = position - low
    return values[low] * (1 - remainder) + values[high] * remainder


def analyze_baron(games, bootstrap_resamples=500, seed=20260403):
    """Summarize Baron moments and a game-clustered Mantel–Haenszel risk ratio."""
    moments = baron_moments(games)
    by_time = {}
    for index, (start, end, label) in enumerate(TIME_BANDS):
        period_moments = [moment for moment in moments if moment["t"] >= start and (end is None or moment["t"] < end)]
        by_time[label] = {
            "headcounts": _headcount_summary(period_moments),
            "adjusted": _adjusted_ratio(period_moments, bootstrap_resamples, seed + index + 1),
        }
    by_season = {}
    for season in sorted({moment["season"] for moment in moments}):
        season_moments = [moment for moment in moments if moment["season"] == season]
        by_season[str(season)] = {
            "headcounts": _headcount_summary(season_moments),
            "adjusted": _adjusted_ratio(season_moments, bootstrap_resamples, seed + int(season)),
        }
    return {
        "headcounts": _headcount_summary(moments),
        "adjusted": _adjusted_ratio(moments, bootstrap_resamples, seed),
        "by_time": by_time,
        "by_season": by_season,
        "moments": moments,
    }
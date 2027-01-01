import random
from collections import defaultdict

from .baron import (
    BARON_RESPAWN,
    LEAD_BANDS,
    TIME_BANDS,
    _alive_at,
    _alive_state_data,
    _baron_events,
    _baron_spawn,
    _game_key,
    _mh_risk_ratio,
    _percentile,
    _rosters,
    _season,
    _stratum,
)
from .slips import lead_at


EPISODE_WINDOW = 20
EPISODE_GAP = 90
RESULT_WINDOW = 80


def _baron_is_up(second, spawn, baron_events):
    next_spawn = spawn
    for event in baron_events:
        taken_at = event.get("t", -1)
        if taken_at < next_spawn:
            continue
        if taken_at > second:
            break
        next_spawn = taken_at + BARON_RESPAWN
    return second >= next_spawn


def _team_for_player(game, player_id):
    player = game.get("players", {}).get(str(player_id))
    return str(player.get("team")) if player and player.get("team") is not None else None


def _kill_events(game):
    events = [
        (event.get("t", -1), index, event)
        for index, event in enumerate(game.get("events", []))
        if event.get("kind") == "kill" and event.get("victim") is not None
    ]
    return [event for _, _, event in sorted(events, key=lambda row: (row[0], row[1]))]


def _first_take(second, leader, opponent, baron_events):
    for event in baron_events:
        taken_at = event.get("t", -1)
        team = str(event.get("team"))
        if second + EPISODE_WINDOW < taken_at <= second + RESULT_WINDOW and team in {leader, opponent}:
            return ("leader" if team == leader else "opponent"), taken_at
    return "nobody", None


def _life_signals(game, player_id):
    result = []
    for event in game.get("events", []):
        if event.get("kind") == "respawn" and str(event.get("player")) == str(player_id):
            result.append(event.get("t", -1))
    result.extend(
        row[0]
        for row in game.get("pos", [])
        if len(row) >= 5 and str(row[1]) == str(player_id) and bool(row[4])
    )
    return sorted(result)


def _respawn_seconds_left(game, player_id, death_at, check_at):
    signal = next((second for second in _life_signals(game, player_id) if second > death_at + 3), None)
    return None if signal is None else max(0, signal - check_at)


def _bands(second, lead):
    time_band = next(
        label for start, end, label in TIME_BANDS
        if second >= start and (end is None or second < end)
    )
    lead_band = next(
        label for start, end, label in LEAD_BANDS
        if lead >= start and (end is None or lead < end)
    )
    return time_band, lead_band


def _episode(game, game_index, second, leader, opponent, lead, first_kill, baron_events):
    leader_kills = []
    opponent_kills = []
    for event in _kill_events(game):
        event_second = event.get("t", -1)
        if not second <= event_second <= second + EPISODE_WINDOW:
            continue
        victim_team = _team_for_player(game, event.get("victim"))
        if victim_team == leader and str(event.get("victim")) != str(first_kill.get("victim")):
            leader_kills.append(event)
        elif victim_team == opponent:
            opponent_kills.append(event)

    group = "second" if leader_kills else "traded" if opponent_kills else "alone"
    group_event = leader_kills[0] if leader_kills else opponent_kills[0] if opponent_kills else None
    outcome, taken_at = _first_take(second, leader, opponent, baron_events)
    end_of_first_20 = second + EPISODE_WINDOW
    death_events = [first_kill] + [
        event for event in _kill_events(game)
        if second <= event.get("t", -1) <= end_of_first_20
    ]
    respawns = []
    seen_players = set()
    for event in death_events:
        player_id = str(event.get("victim"))
        if player_id in seen_players:
            continue
        seen_players.add(player_id)
        respawns.append({
            "player": player_id,
            "seconds": _respawn_seconds_left(game, player_id, event.get("t", second), end_of_first_20),
        })
    time_band, lead_band = _bands(second, lead)
    teams = game.get("teams", {})
    leader_info = next((info for team, info in teams.items() if str(team) == leader), {})
    opponent_info = next((info for team, info in teams.items() if str(team) == opponent), {})
    return {
        "game_id": _game_key(game, game_index),
        "season": _season(game),
        "date": game.get("date"),
        "event": game.get("event") or game.get("series_id"),
        "stage": game.get("stage"),
        "number": game.get("number"),
        "team": leader,
        "team_name": leader_info.get("name") or leader,
        "opponent": opponent,
        "opponent_name": opponent_info.get("name") or opponent,
        "side": leader_info.get("side"),
        "t": second,
        "lead": lead,
        "lead_band": lead_band,
        "time_band": time_band,
        "group": group,
        "outcome": outcome,
        "taken_at": taken_at,
        "opponent_lost_too": bool(opponent_kills),
        "won": game.get("winner") is not None and str(game.get("winner")) == leader,
        "second_death_at": leader_kills[0].get("t") if leader_kills else None,
        "trade_at": opponent_kills[0].get("t") if not leader_kills and opponent_kills else None,
        "markers": {
            "first_death": second,
            "second_death_or_trade": group_event.get("t") if group_event else None,
            "twenty_seconds_end": end_of_first_20,
            "baron_take": taken_at,
        },
        "respawn_seconds_left": respawns,
    }


def find_episodes(games):
    """Find lead-team first deaths on Baron-up, with only first-20-second grouping."""
    episodes = []
    for game_index, game in enumerate(games):
        teams = game.get("teams", {})
        if len(teams) != 2:
            continue
        rosters = _rosters(game)
        if any(len(rosters.get(str(team), [])) != 5 for team in teams):
            continue
        length = int(game.get("length", 0) or 0)
        spawn = _baron_spawn(game)
        baron_events = _baron_events(game)
        positions, transitions = _alive_state_data(game)
        team_ids = [str(team) for team in teams]
        player_teams = {
            str(player_id): str(player.get("team"))
            for player_id, player in game.get("players", {}).items()
            if player.get("team") is not None
        }
        previous_start = None
        for event in _kill_events(game):
            second = event.get("t", -1)
            victim = str(event.get("victim"))
            leader = player_teams.get(victim)
            if leader not in team_ids:
                continue
            if previous_start is not None and second - previous_start < EPISODE_GAP:
                continue
            if length < second + RESULT_WINDOW + 10:
                continue
            if not _baron_is_up(second, spawn, baron_events):
                continue
            lead = lead_at(game, leader, second - 1)
            if lead < LEAD_BANDS[0][0]:
                continue
            alive = _alive_at(leader, second - 1, rosters, positions, transitions)
            opponent = next(team for team in team_ids if team != leader)
            opposing_alive = _alive_at(opponent, second - 1, rosters, positions, transitions)
            if alive != 5 or opposing_alive != 5:
                continue
            if any(second <= take.get("t", -1) <= second + EPISODE_WINDOW for take in baron_events):
                continue
            episodes.append(_episode(game, game_index, second, leader, opponent, lead, event, baron_events))
            previous_start = second
    return episodes


def _summary(episodes):
    return {
        "episodes": len(episodes),
        "second": sum(episode["group"] == "second" for episode in episodes),
        "traded": sum(episode["group"] == "traded" for episode in episodes),
        "alone": sum(episode["group"] == "alone" for episode in episodes),
        "opponent_takes": sum(episode["outcome"] == "opponent" for episode in episodes),
        "leader_takes": sum(episode["outcome"] == "leader" for episode in episodes),
        "opponent_lost_too": sum(bool(episode.get("opponent_lost_too")) for episode in episodes),
        "games_won": len({episode["game_id"] for episode in episodes if episode["won"]}),
        "games": len({episode["game_id"] for episode in episodes}),
    }


def _group_summary(episodes):
    result = _summary(episodes)
    for group in ("second", "traded", "alone"):
        result.pop(group)
    total = result["episodes"]
    result["opponent_rate"] = result["opponent_takes"] / total if total else 0
    result["leader_rate"] = result["leader_takes"] / total if total else 0
    return result


def _summary_by_group(episodes):
    return {
        group: _group_summary([episode for episode in episodes if episode["group"] == group])
        for group in ("second", "traded", "alone")
    }


def _comparison_cells(episodes):
    result = []
    for _, _, time_band in TIME_BANDS:
        for _, _, lead_band in LEAD_BANDS:
            cell = [
                episode for episode in episodes
                if episode["time_band"] == time_band and episode["lead_band"] == lead_band
            ]
            result.append({
                "time_band": time_band,
                "lead_band": lead_band,
                "second": _group_summary([episode for episode in cell if episode["group"] == "second"]),
                "no_second": _group_summary([episode for episode in cell if episode["group"] != "second"]),
            })
    return result


def _comparison_marginals(episodes):
    result = []
    for dimension, field, bands in (
        ("time", "time_band", TIME_BANDS),
        ("lead", "lead_band", LEAD_BANDS),
    ):
        for _, _, label in bands:
            rows = [episode for episode in episodes if episode[field] == label]
            result.append({
                "dimension": dimension,
                "band": label,
                "second": _group_summary([episode for episode in rows if episode["group"] == "second"]),
                "no_second": _group_summary([episode for episode in rows if episode["group"] != "second"]),
            })
    return result


def _by_label(episodes, field, labels):
    result = {}
    for label in labels:
        if field == "season":
            rows = [episode for episode in episodes if str(episode[field]) == str(label)]
        else:
            rows = [episode for episode in episodes if episode[field] == label]
        result[label] = {**_summary(rows), "by_group": _summary_by_group(rows)}
    return result


def _cells(episodes, seasons, team=None):
    result = []
    for season in seasons:
        for _, _, lead_band in LEAD_BANDS:
            for _, _, time_band in TIME_BANDS:
                rows = [
                    episode for episode in episodes
                    if episode["season"] == season
                    and episode["lead_band"] == lead_band
                    and episode["time_band"] == time_band
                ]
                if not rows:
                    continue
                cell = {
                    "season": season,
                    "lead_band": lead_band,
                    "time_band": time_band,
                    **_summary(rows),
                    "by_group": _summary_by_group(rows),
                }
                if team is not None:
                    cell["team"] = team
                result.append(cell)
    return result


def _adjusted_ratio(episodes, bootstrap_resamples, seed):
    empty = {
        "second_opponent": 0,
        "second_other": 0,
        "other_opponent": 0,
        "other_other": 0,
    }
    per_game = defaultdict(lambda: defaultdict(lambda: dict(empty)))
    for episode in episodes:
        stratum = _stratum(episode)
        exposure = "second" if episode["group"] == "second" else "other"
        outcome = "opponent" if episode["outcome"] == "opponent" else "other"
        per_game[episode["game_id"]][stratum][f"{exposure}_{outcome}"] += 1

    def mh_counts(game_counts):
        counts = defaultdict(lambda: dict(empty))
        for strata in game_counts.values():
            for stratum, values in strata.items():
                for key, value in values.items():
                    counts[stratum][key] += value
        adapted = {
            stratum: {
                "4v5_opponent": values["second_opponent"],
                "4v5_other": values["second_other"],
                "5v5_opponent": values["other_opponent"],
                "5v5_other": values["other_other"],
            }
            for stratum, values in counts.items()
        }
        return _mh_risk_ratio(adapted), counts

    ratio, counts = mh_counts(per_game)
    estimates = []
    game_items = list(per_game.values())
    randomizer = random.Random(seed)
    if ratio is not None and len(game_items) > 1:
        for _ in range(bootstrap_resamples):
            sampled_games = [game_items[randomizer.randrange(len(game_items))] for _ in game_items]
            estimate, _ = mh_counts({str(index): values for index, values in enumerate(sampled_games)})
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
        "strata": {
            f"{time_band} | {lead_band}": values
            for (time_band, lead_band), values in counts.items()
        },
    }


def analyze_episodes(games, bootstrap_resamples=500, seed=20260404):
    """Summarize episode groups, Baron takes, wins, and a game-resampled adjusted ratio."""
    episodes = find_episodes(games)
    seasons = sorted({episode["season"] for episode in episodes})
    by_team = {}
    teams = {}
    for episode in episodes:
        teams[episode["team"]] = episode["team_name"]
    for team in sorted(teams):
        rows = [episode for episode in episodes if episode["team"] == team]
        by_team[team] = {
            "name": teams[team],
            **_summary(rows),
            "by_group": {
                **_summary_by_group(rows),
            },
            "cells": _cells(rows, seasons, team),
        }
    by_season = _by_label(episodes, "season", [str(season) for season in seasons])
    for season in seasons:
        season_episodes = [episode for episode in episodes if episode["season"] == season]
        by_season[str(season)]["adjusted"] = _adjusted_ratio(
            season_episodes, bootstrap_resamples, seed + int(season)
        )
    return {
        "summary": _summary(episodes),
        "by_group": {
            **_summary_by_group(episodes),
        },
        "comparison_cells": _comparison_cells(episodes),
        "comparison_marginals": _comparison_marginals(episodes),
        "by_season": by_season,
        "by_lead_band": _by_label(episodes, "lead_band", [label for _, _, label in LEAD_BANDS]),
        "by_time_band": _by_label(episodes, "time_band", [label for _, _, label in TIME_BANDS]),
        "cells": _cells(episodes, seasons),
        "by_team": by_team,
        "adjusted": _adjusted_ratio(episodes, bootstrap_resamples, seed),
        "episodes_data": episodes,
    }
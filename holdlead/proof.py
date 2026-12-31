import math
import random

from .slips import SLIP_KINDS, find_slips, lead_minutes


SHUFFLES = 10_000
SEED = 20260403
MINIMUM_LED_GAMES = 15
MINIMUM_HALF_LED_GAMES = 5


def split_team_games(games):
    """Split each team's date-ordered games at a whole-series boundary."""
    grouped = {}
    for index, game in enumerate(games):
        for team in game.get("teams", {}):
            team_id = str(team)
            series_id = game.get("series_id")
            if series_id is None:
                series_id = game.get("game_id")
            if series_id is None:
                series_id = f"__game_{index}"
            series_id = str(series_id)
            series = grouped.setdefault(team_id, {}).setdefault(
                series_id, {"date": game.get("date") or "", "games": []}
            )
            game_date = game.get("date") or ""
            if game_date and (not series["date"] or game_date < series["date"]):
                series["date"] = game_date
            series["games"].append(game)

    result = {}
    for team_id, series_by_id in grouped.items():
        series = sorted(
            series_by_id.items(),
            key=lambda item: (
                item[1]["date"],
                min((game.get("number") or 0) for game in item[1]["games"]),
                item[0],
            ),
        )
        total_games = sum(len(item[1]["games"]) for item in series)
        if len(series) < 2:
            earlier_series = series
            later_series = []
        else:
            prefix = 0
            choices = []
            for boundary in range(1, len(series)):
                prefix += len(series[boundary - 1][1]["games"])
                choices.append((abs(total_games - 2 * prefix), boundary))
            _, boundary = min(choices)
            earlier_series = series[:boundary]
            later_series = series[boundary:]
        result[team_id] = {
            "earlier": [game for _, item in earlier_series for game in item["games"]],
            "later": [game for _, item in later_series for game in item["games"]],
        }
    return result


def _half_summary(games, team_id):
    summary = {
        "games": len(games),
        "games_led": 0,
        "led_lost": 0,
        "wins": 0,
        "lead_minutes": 0.0,
        "slips": 0,
        "kinds": {kind: 0 for kind in SLIP_KINDS},
        "led_games_by_slips": {"0": 0, "1": 0, "2+": 0},
        "led_won_by_slips": {"0": 0, "1": 0, "2+": 0},
    }
    for game in games:
        won = game.get("winner") is not None and str(game.get("winner")) == team_id
        summary["wins"] += int(won)
        minutes = lead_minutes(game, team_id)
        slips = find_slips(game, team_id)
        summary["lead_minutes"] += minutes
        summary["slips"] += len(slips)
        for slip in slips:
            if slip["kind"] in summary["kinds"]:
                summary["kinds"][slip["kind"]] += 1
        if minutes >= 1:
            summary["games_led"] += 1
            summary["led_lost"] += int(not won)
            bucket = "0" if len(slips) == 0 else "1" if len(slips) == 1 else "2+"
            summary["led_games_by_slips"][bucket] += 1
            summary["led_won_by_slips"][bucket] += int(won)
    summary["rate"] = summary["slips"] * 10 / summary["lead_minutes"] if summary["lead_minutes"] else 0.0
    summary["led_lost_share"] = summary["led_lost"] / summary["games_led"] if summary["games_led"] else 0.0
    summary["win_share"] = summary["wins"] / summary["games"] if summary["games"] else 0.0
    summary["kind_shares"] = {
        kind: count / summary["slips"] if summary["slips"] else 0.0
        for kind, count in summary["kinds"].items()
    }
    return summary


def _correlation(left, right):
    if len(left) < 2 or len(left) != len(right):
        return None
    left_mean = sum(left) / len(left)
    right_mean = sum(right) / len(right)
    left_delta = [value - left_mean for value in left]
    right_delta = [value - right_mean for value in right]
    left_sum = sum(value * value for value in left_delta)
    right_sum = sum(value * value for value in right_delta)
    if left_sum == 0 or right_sum == 0:
        return None
    covariance = sum(x * y for x, y in zip(left_delta, right_delta))
    return covariance / math.sqrt(left_sum * right_sum)


def _permutation_p(left, right, seed):
    observed = _correlation(left, right)
    if observed is None:
        return None
    randomizer = random.Random(seed)
    shuffled = list(right)
    at_least_as_high = 0
    for _ in range(SHUFFLES):
        randomizer.shuffle(shuffled)
        correlation = _correlation(left, shuffled)
        if correlation is not None and correlation >= observed - 1e-12:
            at_least_as_high += 1
    return (at_least_as_high + 1) / (SHUFFLES + 1)


def _least_squares_residuals(predictor, outcome):
    predictor_mean = sum(predictor) / len(predictor)
    outcome_mean = sum(outcome) / len(outcome)
    variance = sum((value - predictor_mean) ** 2 for value in predictor)
    slope = (
        sum((x - predictor_mean) * (y - outcome_mean) for x, y in zip(predictor, outcome)) / variance
        if variance
        else 0.0
    )
    intercept = outcome_mean - slope * predictor_mean
    residuals = [y - (intercept + slope * x) for x, y in zip(predictor, outcome)]
    tolerance = max(1.0, max((abs(value) for value in outcome), default=0.0)) * 1e-12
    return [0.0 if abs(value) <= tolerance else value for value in residuals]


def _question(left, right, seed, threshold, points=None):
    correlation = _correlation(left, right)
    p_value = _permutation_p(left, right, seed)
    result = {
        "correlation": correlation,
        "p": p_value,
        "answer": "yes" if p_value is not None and p_value < threshold else "We could not show it",
    }
    if points is not None:
        result["points"] = points
    return result


def _point(team, earlier, later, earlier_value, later_value):
    return {
        "team": team["team"],
        "name": team["name"],
        "earlier": earlier_value,
        "later": later_value,
        "earlier_games_led": earlier["games_led"],
        "later_games_led": later["games_led"],
    }


def _practical_check(teams):
    ordered = sorted(teams, key=lambda team: (team["earlier"]["rate"], team["name"].casefold(), team["team"]))
    if len(ordered) < 3:
        return {"available": False, "high": None, "low": None}
    group_size = max(1, len(ordered) // 3)

    def summarize(group):
        led = sum(team["later"]["games_led"] for team in group)
        lost = sum(team["later"]["led_lost"] for team in group)
        return {
            "teams": [team["team"] for team in group],
            "team_names": [team["name"] for team in group],
            "games_led": led,
            "led_lost": lost,
            "share": lost / led if led else None,
        }

    return {
        "available": True,
        "high": summarize(ordered[-group_size:]),
        "low": summarize(ordered[:group_size]),
    }


def _slip_buckets(games):
    buckets = {bucket: {"games": 0, "won": 0} for bucket in ("0", "1", "2+")}
    for game in games:
        for team_id in game.get("teams", {}):
            team_id = str(team_id)
            if lead_minutes(game, team_id) < 1:
                continue
            slips = find_slips(game, team_id)
            bucket = "0" if len(slips) == 0 else "1" if len(slips) == 1 else "2+"
            buckets[bucket]["games"] += 1
            buckets[bucket]["won"] += int(game.get("winner") is not None and str(game.get("winner")) == team_id)
    return [
        {
            "bucket": bucket,
            **values,
            "share_won": values["won"] / values["games"] if values["games"] else None,
        }
        for bucket, values in buckets.items()
    ]


def analyze_proof(games, seed=SEED):
    """Build the split-half correlation tests and coach-facing summaries."""
    split = split_team_games(games)
    teams = []
    for team_id, halves in split.items():
        team_info = next(
            (game.get("teams", {}).get(team_id) or game.get("teams", {}).get(str(team_id)) for game in halves["earlier"] + halves["later"]),
            {},
        ) or {}
        earlier = _half_summary(halves["earlier"], team_id)
        later = _half_summary(halves["later"], team_id)
        if (
            earlier["games_led"] + later["games_led"] >= MINIMUM_LED_GAMES
            and earlier["games_led"] >= MINIMUM_HALF_LED_GAMES
            and later["games_led"] >= MINIMUM_HALF_LED_GAMES
        ):
            teams.append({"team": team_id, "name": team_info.get("name") or team_id, "earlier": earlier, "later": later})
    teams.sort(key=lambda team: (team["name"].casefold(), team["team"]))

    early_rate = [team["earlier"]["rate"] for team in teams]
    late_rate = [team["later"]["rate"] for team in teams]
    early_loss = [team["earlier"]["led_lost_share"] for team in teams]
    late_loss = [team["later"]["led_lost_share"] for team in teams]
    rate_points = [
        _point(team, team["earlier"], team["later"], team["earlier"]["rate"], team["later"]["rate"])
        for team in teams
    ]
    loss_points = [
        _point(team, team["earlier"], team["later"], team["earlier"]["led_lost_share"], team["later"]["led_lost_share"])
        for team in teams
    ]
    rate = _question(early_rate, late_rate, seed, 0.05, rate_points)
    lost = _question(early_loss, late_loss, seed + 1, 0.05, loss_points)

    early_win_share = [team["earlier"]["win_share"] for team in teams]
    fair_early = _least_squares_residuals(early_win_share, early_loss) if teams else []
    fair_late = _least_squares_residuals(early_win_share, late_loss) if teams else []
    fairness = _question(fair_early, fair_late, seed + 2, 0.05)

    kinds = []
    for index, kind in enumerate(SLIP_KINDS):
        kinds.append(
            {
                "kind": kind,
                **_question(
                    [team["earlier"]["kind_shares"][kind] for team in teams],
                    [team["later"]["kind_shares"][kind] for team in teams],
                    seed + 3 + index,
                    0.01,
                ),
            }
        )

    return {
        "seed": seed,
        "shuffles": SHUFFLES,
        "minimum_led_games": MINIMUM_LED_GAMES,
        "minimum_half_led_games": MINIMUM_HALF_LED_GAMES,
        "eligible_teams": len(teams),
        "teams": teams,
        "rate": rate,
        "led_loss": lost,
        "fairness": fairness,
        "kinds": kinds,
        "practical": _practical_check(teams),
        "slip_buckets": _slip_buckets(games),
    }
import math
import random

from .slips import SLIP_KINDS, find_slips, lead_minutes


SHUFFLES = 10_000
SEED = 20260403
BOOTSTRAPS = 1_000
RANDOM_SPLITS = 1_000
POWER_SIMULATIONS = 2_000
MINIMUM_LED_GAMES = 15
MINIMUM_HALF_LED_GAMES = 5


def _group_team_series(games):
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
        result[team_id] = sorted(
            series_by_id.items(),
            key=lambda item: (
                item[1]["date"],
                min((game.get("number") or 0) for game in item[1]["games"]),
                item[0],
            ),
        )
    return result


def _balanced_random_partition(series_count, randomizer):
    order = list(range(series_count))
    randomizer.shuffle(order)
    midpoint = series_count // 2
    return order[:midpoint], order[midpoint:]


def split_random_team_games(games, seed=SEED):
    """Randomly split each team's complete series into balanced halves."""
    randomizer = random.Random(seed)
    result = {}
    for team_id, series in _group_team_series(games).items():
        earlier_indices, later_indices = _balanced_random_partition(len(series), randomizer)
        result[team_id] = {
            "earlier": [game for index in earlier_indices for game in series[index][1]["games"]],
            "later": [game for index in later_indices for game in series[index][1]["games"]],
        }
    return result


def split_team_games(games):
    """Split each team's date-ordered games at a whole-series boundary."""
    result = {}
    for team_id, series in _group_team_series(games).items():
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


def _empty_totals():
    return {
        "games": 0,
        "games_led": 0,
        "led_lost": 0,
        "wins": 0,
        "lead_minutes": 0.0,
        "slips": 0,
        "kinds": {kind: 0 for kind in SLIP_KINDS},
        "led_games_by_slips": {"0": 0, "1": 0, "2+": 0},
        "led_won_by_slips": {"0": 0, "1": 0, "2+": 0},
    }


def _game_totals(game, team_id):
    won = game.get("winner") is not None and str(game.get("winner")) == team_id
    minutes = lead_minutes(game, team_id)
    slips = find_slips(game, team_id)
    totals = _empty_totals()
    totals["games"] = 1
    totals["wins"] = int(won)
    totals["lead_minutes"] = minutes
    totals["slips"] = len(slips)
    for slip in slips:
        if slip["kind"] in totals["kinds"]:
            totals["kinds"][slip["kind"]] += 1
    if minutes >= 1:
        totals["games_led"] = 1
        totals["led_lost"] = int(not won)
        bucket = "0" if not slips else "1" if len(slips) == 1 else "2+"
        totals["led_games_by_slips"][bucket] = 1
        totals["led_won_by_slips"][bucket] = int(won)
    return totals, slips


def _add_totals(parts):
    summary = _empty_totals()
    for part in parts:
        for key in ("games", "games_led", "led_lost", "wins", "lead_minutes", "slips"):
            summary[key] += part[key]
        for key in ("kinds", "led_games_by_slips", "led_won_by_slips"):
            for name, value in part[key].items():
                summary[key][name] += value
    summary["rate"] = summary["slips"] * 10 / summary["lead_minutes"] if summary["lead_minutes"] else 0.0
    summary["led_lost_share"] = summary["led_lost"] / summary["games_led"] if summary["games_led"] else 0.0
    summary["win_share"] = summary["wins"] / summary["games"] if summary["games"] else 0.0
    summary["kind_shares"] = {
        kind: count / summary["slips"] if summary["slips"] else 0.0
        for kind, count in summary["kinds"].items()
    }
    return summary


def _prepare_team_series(games):
    grouped = _group_team_series(games)
    result = {}
    for team_id, series in grouped.items():
        records = []
        game_records = []
        for series_id, item in series:
            cached_games = []
            for game in item["games"]:
                totals, slips = _game_totals(game, team_id)
                cached = {"game": game, "totals": totals, "slips": slips}
                cached_games.append(cached)
                game_records.append(cached)
            records.append({
                "id": series_id,
                "date": item["date"],
                "game_count": len(cached_games),
                "totals": _add_totals([cached["totals"] for cached in cached_games]),
                "games": cached_games,
            })
        result[team_id] = {"series": records, "games": game_records}
    return result


def _half_summary(series):
    return _add_totals([item["totals"] for item in series])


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


def _percentile(values, fraction):
    ordered = sorted(values)
    if not ordered:
        return None
    position = (len(ordered) - 1) * fraction
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    remainder = position - low
    return ordered[low] * (1 - remainder) + ordered[high] * remainder


def _poisson(randomizer, mean):
    if mean <= 0:
        return 0
    if mean < 30:
        threshold = math.exp(-mean)
        product = 1.0
        count = 0
        while product > threshold:
            count += 1
            product *= randomizer.random()
        return count - 1

    root = math.sqrt(mean)
    b = 0.931 + 2.53 * root
    a = -0.059 + 0.02483 * b
    inverse_alpha = 1.1239 + 1.1328 / (b - 3.4)
    v_r = 0.9277 - 3.6224 / (b - 2)
    while True:
        u = randomizer.random() - 0.5
        v = randomizer.random()
        us = 0.5 - abs(u)
        if us <= 0 or v <= 0:
            continue
        count = math.floor((2 * a / us + b) * u + mean + 0.43)
        if us >= 0.07 and v <= v_r:
            return count
        if count < 0 or (us < 0.013 and v > us):
            continue
        if math.log(v * inverse_alpha / (a / (us * us) + b)) <= (
            -mean + count * math.log(mean) - math.lgamma(count + 1)
        ):
            return count


def simulate_slip_rate_carryover(
    lead_minutes,
    mean_rate,
    coefficient_variation,
    seed=SEED,
    simulations=POWER_SIMULATIONS,
):
    """Simulate shared team rates and Poisson slip counts at observed exposures."""
    exposures = [
        (earlier / 10, later / 10)
        for earlier, later in lead_minutes
        if earlier > 0 and later > 0
    ]
    if len(exposures) < 2 or mean_rate <= 0 or coefficient_variation < 0 or simulations < 1:
        return {
            "available": False,
            "simulations": simulations,
            "average_correlation": None,
            "middle_95": {"low": None, "high": None},
            "correlations": [],
        }

    log_variance = math.log1p(coefficient_variation ** 2)
    log_mean = math.log(mean_rate) - log_variance / 2
    log_scale = math.sqrt(log_variance)
    randomizer = random.Random(seed)
    correlations = []
    for _ in range(simulations):
        earlier_rates = []
        later_rates = []
        for earlier_exposure, later_exposure in exposures:
            team_rate = math.exp(log_mean + log_scale * randomizer.gauss(0, 1))
            earlier_rates.append(_poisson(randomizer, team_rate * earlier_exposure) / earlier_exposure)
            later_rates.append(_poisson(randomizer, team_rate * later_exposure) / later_exposure)
        correlation = _correlation(earlier_rates, later_rates)
        if correlation is not None:
            correlations.append(correlation)
    return {
        "available": bool(correlations),
        "simulations": simulations,
        "successful_simulations": len(correlations),
        "average_correlation": sum(correlations) / len(correlations) if correlations else None,
        "middle_95": {
            "low": _percentile(correlations, 0.025),
            "high": _percentile(correlations, 0.975),
        },
        "correlations": correlations,
    }


def _slip_rate_power(teams):
    exposures = []
    total_rates = []
    average_slips = []
    for team in teams:
        earlier = team["earlier"]
        later = team["later"]
        lead_minutes = earlier["lead_minutes"] + later["lead_minutes"]
        exposure = lead_minutes / 10
        if exposure <= 0:
            continue
        total_rates.append((earlier["slips"] + later["slips"]) / exposure)
        exposures.append((earlier["lead_minutes"], later["lead_minutes"]))
        average_slips.append((earlier["slips"] + later["slips"]) / 2)

    mean_rate = sum(total_rates) / len(total_rates) if total_rates else 0.0
    if len(total_rates) < 2 or mean_rate <= 0:
        return {
            "available": False,
            "teams": len(total_rates),
            "simulations": POWER_SIMULATIONS,
            "coefficient_variation": None,
            "typical_slips_per_half": None,
            "average_correlation": None,
            "middle_95": {"low": None, "high": None},
        }

    observed_variance = sum((rate - mean_rate) ** 2 for rate in total_rates) / (len(total_rates) - 1)
    poisson_variance = sum(
        mean_rate / ((earlier + later) / 10)
        for earlier, later in exposures
        if earlier + later > 0
    ) / len(exposures)
    excess_variance = max(0.0, observed_variance - poisson_variance)
    coefficient_variation = math.sqrt(excess_variance) / mean_rate
    simulation = simulate_slip_rate_carryover(
        exposures,
        mean_rate,
        coefficient_variation,
        seed=SEED + 20,
    )
    typical_slips = _percentile(average_slips, 0.5)
    return {
        "available": simulation["available"],
        "teams": len(total_rates),
        "simulations": simulation["simulations"],
        "successful_simulations": simulation["successful_simulations"],
        "mean_rate_per_10_lead_minutes": mean_rate,
        "observed_rate_standard_deviation": math.sqrt(observed_variance),
        "poisson_rate_standard_deviation": math.sqrt(poisson_variance),
        "estimated_team_rate_standard_deviation": math.sqrt(excess_variance),
        "coefficient_variation": coefficient_variation,
        "typical_slips_per_half": typical_slips,
        "average_correlation": simulation["average_correlation"],
        "middle_95": simulation["middle_95"],
    }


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


def _solve_linear(matrix, vector):
    size = len(vector)
    augmented = [list(row) + [value] for row, value in zip(matrix, vector)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor:
                augmented[row] = [
                    value - factor * pivot_value
                    for value, pivot_value in zip(augmented[row], augmented[column])
                ]
    return [augmented[row][-1] for row in range(size)]


def _fit_logistic(rows):
    """Fit loss ~ kind + minute + lead with standardized predictors."""
    if len(rows) < 5:
        return None
    raw = [
        [
            float(row["kind"] == "caught-objective"),
            float(row["minute"]),
            float(row["lead_before"]),
        ]
        for row in rows
    ]
    means = [sum(row[column] for row in raw) / len(raw) for column in range(3)]
    scales = [
        math.sqrt(sum((row[column] - means[column]) ** 2 for row in raw) / len(raw))
        for column in range(3)
    ]
    if any(scale < 1e-12 for scale in scales):
        return None
    design = [
        [1.0] + [(value - means[column]) / scales[column] for column, value in enumerate(row)]
        for row in raw
    ]
    outcomes = [float(bool(row["lost"])) for row in rows]
    coefficients = [0.0] * 4
    for _ in range(100):
        gradient = [0.0] * 4
        information = [[0.0] * 4 for _ in range(4)]
        for values, outcome in zip(design, outcomes):
            linear = max(-30.0, min(30.0, sum(value * coefficient for value, coefficient in zip(values, coefficients))))
            probability = 1 / (1 + math.exp(-linear))
            weight = probability * (1 - probability)
            residual = outcome - probability
            for left in range(4):
                gradient[left] += values[left] * residual
                for right in range(4):
                    information[left][right] += values[left] * values[right] * weight
        step = _solve_linear(information, gradient)
        if step is None:
            return None
        maximum_step = max(abs(value) for value in step)
        if maximum_step > 5:
            step = [value * 5 / maximum_step for value in step]
        coefficients = [value + delta for value, delta in zip(coefficients, step)]
        if max(abs(value) for value in step) < 1e-8:
            break
    log_odds = coefficients[1] / scales[0]
    if not math.isfinite(log_odds) or abs(log_odds) > 700:
        return None
    return {"odds_ratio": math.exp(log_odds)}


def logistic_adjustment(rows, seed=SEED):
    """Estimate the adjusted kind odds ratio and game-cluster bootstrap range."""
    rows = list(rows)
    games = {}
    for index, row in enumerate(rows):
        game_id = row.get("game_id")
        if game_id is None:
            game_id = f"__row_{index}"
        games.setdefault(str(game_id), []).append(row)
    estimate = _fit_logistic(rows)
    result = {
        "available": estimate is not None,
        "rows": len(rows),
        "games": len(games),
        "resamples": BOOTSTRAPS,
        "successful_resamples": 0,
        "seed": seed,
        "odds_ratio": estimate["odds_ratio"] if estimate else None,
        "standard_error": None,
        "lower": None,
        "upper": None,
    }
    if estimate is None or len(games) < 2:
        result["available"] = False
        return result

    game_rows = list(games.values())
    randomizer = random.Random(seed)
    estimates = []
    for _ in range(BOOTSTRAPS):
        sample = []
        for _ in game_rows:
            sample.extend(game_rows[randomizer.randrange(len(game_rows))])
        fitted = _fit_logistic(sample)
        if fitted is not None:
            estimates.append(fitted["odds_ratio"])
    result["successful_resamples"] = len(estimates)
    if len(estimates) < BOOTSTRAPS * 0.8:
        result["available"] = False
        return result
    estimates.sort()
    log_estimates = [math.log(value) for value in estimates]
    mean_log_estimate = sum(log_estimates) / len(log_estimates)
    result["standard_error"] = math.sqrt(
        sum((value - mean_log_estimate) ** 2 for value in log_estimates) / (len(log_estimates) - 1)
    )

    def percentile(fraction):
        position = (len(estimates) - 1) * fraction
        low = int(position)
        high = min(low + 1, len(estimates) - 1)
        remainder = position - low
        return estimates[low] * (1 - remainder) + estimates[high] * remainder

    result["lower"] = percentile(0.025)
    result["upper"] = percentile(0.975)
    return result


def analyze_caught_adjustment(games, seed=SEED, team_series=None):
    if team_series is None:
        team_series = _prepare_team_series(games)
    game_indices = {id(game): index for index, game in enumerate(games)}
    rows = []
    for team_id, data in team_series.items():
        for cached in data["games"]:
            game = cached["game"]
            game_id = game.get("game_id")
            if game_id is None:
                game_id = game.get("series_id") or f"__game_{game_indices[id(game)]}"
            lost = not cached["totals"]["wins"]
            for slip in cached["slips"]:
                if slip["kind"] not in {"caught-objective", "caught"}:
                    continue
                rows.append({
                    "game_id": str(game_id),
                    "kind": slip["kind"],
                    "minute": slip["start"] / 60,
                    "lead_before": slip["lead_before"],
                    "lost": int(lost),
                })
    return logistic_adjustment(rows, seed=seed)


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
            "team_count": len(group),
            "games_led": led,
            "led_lost": lost,
            "share": lost / led if led else None,
        }

    return {
        "available": True,
        "high": summarize(ordered[-group_size:]),
        "low": summarize(ordered[:group_size]),
    }


def _slip_buckets(team_series):
    buckets = {bucket: {"games": 0, "won": 0} for bucket in ("0", "1", "2+")}
    for data in team_series.values():
        for cached in data["games"]:
            if cached["totals"]["lead_minutes"] < 1:
                continue
            slips = cached["slips"]
            bucket = "0" if len(slips) == 0 else "1" if len(slips) == 1 else "2+"
            buckets[bucket]["games"] += 1
            buckets[bucket]["won"] += cached["totals"]["wins"]
    return [
        {
            "bucket": bucket,
            **values,
            "share_won": values["won"] / values["games"] if values["games"] else None,
        }
        for bucket, values in buckets.items()
    ]


def _date_series_halves(series):
    total_games = sum(item["game_count"] for item in series)
    if len(series) < 2:
        return series, []
    prefix = 0
    choices = []
    for boundary in range(1, len(series)):
        prefix += series[boundary - 1]["game_count"]
        choices.append((abs(total_games - 2 * prefix), boundary))
    _, boundary = min(choices)
    return series[:boundary], series[boundary:]


def _teams_for_split(team_series, randomizer=None):
    teams = []
    for team_id, data in team_series.items():
        series = data["series"]
        if randomizer is None:
            earlier_series, later_series = _date_series_halves(series)
        else:
            earlier_indices, later_indices = _balanced_random_partition(len(series), randomizer)
            earlier_series = [series[index] for index in earlier_indices]
            later_series = [series[index] for index in later_indices]
        earlier = _half_summary(earlier_series)
        later = _half_summary(later_series)
        if (
            earlier["games_led"] + later["games_led"] >= MINIMUM_LED_GAMES
            and earlier["games_led"] >= MINIMUM_HALF_LED_GAMES
            and later["games_led"] >= MINIMUM_HALF_LED_GAMES
        ):
            first_game = series[0]["games"][0]["game"] if series else {}
            team_info = (
                first_game.get("teams", {}).get(team_id)
                or first_game.get("teams", {}).get(str(team_id))
                or {}
            )
            teams.append({"team": team_id, "name": team_info.get("name") or team_id, "earlier": earlier, "later": later})
    teams.sort(key=lambda team: (team["name"].casefold(), team["team"]))
    return teams


def _split_correlations(teams):
    early_rate = [team["earlier"]["rate"] for team in teams]
    late_rate = [team["later"]["rate"] for team in teams]
    early_loss = [team["earlier"]["led_lost_share"] for team in teams]
    late_loss = [team["later"]["led_lost_share"] for team in teams]
    early_win_share = [team["earlier"]["win_share"] for team in teams]
    fair_early = _least_squares_residuals(early_win_share, early_loss) if teams else []
    fair_late = _least_squares_residuals(early_win_share, late_loss) if teams else []
    return {
        "rate": _correlation(early_rate, late_rate),
        "led_loss": _correlation(early_loss, late_loss),
        "fairness": _correlation(fair_early, fair_late),
    }


def _split_sensitivity(team_series, seed):
    randomizer = random.Random(seed + 10)
    values = {"rate": [], "led_loss": [], "fairness": []}
    for _ in range(RANDOM_SPLITS):
        teams = _teams_for_split(team_series, randomizer)
        correlations = _split_correlations(teams)
        for key in values:
            values[key].append(correlations[key])

    results = {}
    for key, correlations in values.items():
        valid = [value for value in correlations if value is not None and math.isfinite(value)]
        results[key] = {
            "average": sum(valid) / len(valid) if valid else None,
            "middle_95": {
                "low": _percentile(valid, 0.025),
                "high": _percentile(valid, 0.975),
            },
            "valid_splits": len(valid),
            "correlations": correlations,
        }
    return {
        "count": RANDOM_SPLITS,
        "seed": seed + 10,
        "range_definition": "2.5th–97.5th percentiles of split results; split sensitivity, not a confidence interval",
        **results,
    }


def analyze_proof(games, seed=SEED):
    """Build date-split summaries, random-split sensitivity, and power checks."""
    team_series = _prepare_team_series(games)
    teams = _teams_for_split(team_series)

    correlations = _split_correlations(teams)
    rate_points = [
        _point(team, team["earlier"], team["later"], team["earlier"]["rate"], team["later"]["rate"])
        for team in teams
    ]
    loss_points = [
        _point(team, team["earlier"], team["later"], team["earlier"]["led_lost_share"], team["later"]["led_lost_share"])
        for team in teams
    ]
    rate = {"correlation": correlations["rate"], "points": rate_points}
    lost = {"correlation": correlations["led_loss"], "points": loss_points}
    fairness = {"correlation": correlations["fairness"]}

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
        "random_splits": RANDOM_SPLITS,
        "caught_adjustment": analyze_caught_adjustment(games, seed=seed, team_series=team_series),
        "minimum_led_games": MINIMUM_LED_GAMES,
        "minimum_half_led_games": MINIMUM_HALF_LED_GAMES,
        "eligible_teams": len(teams),
        "teams": teams,
        "split_sensitivity": _split_sensitivity(team_series, seed),
        "slip_rate_power": _slip_rate_power(teams),
        "rate": rate,
        "led_loss": lost,
        "fairness": fairness,
        "kinds": kinds,
        "practical": _practical_check(teams),
        "slip_buckets": _slip_buckets(team_series),
    }
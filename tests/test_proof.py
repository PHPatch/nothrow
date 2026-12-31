import random
from datetime import date, timedelta

from holdlead.proof import analyze_proof, split_team_games


def _game(team, number, slips, winner=None, series_id=None):
    team_id = f"team-{team}"
    game_id = f"game-{team}-{number}"
    slip = slips > 0
    gold = [[720, 14000, 10000]]
    if slip:
        gold.extend([[810, 11000, 10000], [900, 10500, 10000]])
    else:
        gold.append([900, 13500, 10000])
    return {
        "game_id": game_id,
        "series_id": series_id or f"series-{team}-{number}",
        "number": number,
        "date": (date(2025, 1, 1) + timedelta(days=number)).isoformat(),
        "teams": {team_id: {"name": team_id, "side": "blue"}, "foil": {"name": "Foil", "side": "red"}},
        "winner": winner or team_id,
        "length": 900,
        "gold": gold,
        "events": [],
    }


def _games(later_counts, earlier_counts=None):
    earlier_counts = earlier_counts or list(range(11))
    games = []
    for team, (early, late) in enumerate(zip(earlier_counts, later_counts)):
        games.extend(_game(team, number, int(number < early)) for number in range(10))
        games.extend(_game(team, number + 10, int(number < late)) for number in range(10))
    return games


def test_correlated_slip_rate_is_shown_as_yes():
    games = _games(list(range(11)))

    result = analyze_proof(games)

    assert result["rate"]["answer"] == "yes"
    assert result["rate"]["p"] < 0.05


def test_shuffled_later_slip_rates_are_not_claimed_to_carry_over():
    randomizer = random.Random(31)
    later = [randomizer.randrange(11) for _ in range(30)]
    earlier = [team % 11 for team in range(30)]

    result = analyze_proof(_games(later, earlier))

    assert result["rate"]["answer"] == "We could not show it"


def test_led_loss_share_carries_over_but_is_explained_by_win_share():
    games = _games(list(range(11)))
    for game in games:
        team_id = next(team for team in game["teams"] if team != "foil")
        team_number = int(team_id.removeprefix("team-"))
        game_number = game["number"] % 10
        game["winner"] = "foil" if game_number < team_number else team_id

    result = analyze_proof(games)

    assert result["led_loss"]["answer"] == "yes"
    assert result["led_loss"]["p"] < 0.05
    assert result["fairness"]["answer"] == "We could not show it"


def test_changing_later_games_never_changes_earlier_half():
    games = _games([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
    before = analyze_proof(games)
    changed = [dict(game, gold=[[720, 14000, 10000], [900, 10500, 10000]]) if game["number"] >= 10 else game for game in games]
    after = analyze_proof(changed)

    assert [team["earlier"] for team in before["teams"]] == [team["earlier"] for team in after["teams"]]


def test_a_series_is_never_split_between_halves():
    games = [_game("one", number, 0, series_id=f"series-{number // 3}") for number in range(18)]

    halves = split_team_games(games)["team-one"]

    earlier_series = {game["series_id"] for game in halves["earlier"]}
    later_series = {game["series_id"] for game in halves["later"]}
    assert earlier_series.isdisjoint(later_series)


def test_teams_need_fifteen_led_games_and_five_in_each_half():
    games = [_game("short", number, 0) for number in range(14)]

    result = analyze_proof(games)

    assert result["eligible_teams"] == 0
    assert result["rate"]["answer"] == "We could not show it"
    assert len(result["kinds"]) == 5


def test_permutation_seed_produces_the_same_p_value():
    games = _games([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])

    first = analyze_proof(games, seed=42)["rate"]["p"]
    second = analyze_proof(games, seed=42)["rate"]["p"]

    assert first == second
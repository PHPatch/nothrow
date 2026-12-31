from holdlead.baron import _mh_risk_ratio, analyze_baron, baron_moments


BLUE = "blue"
RED = "red"


def game(year=2025, length=2300, lead=3000, events=None, blue_alive=5, red_alive=5, tracked=5):
    players = {}
    positions = []
    for team, count in ((BLUE, tracked), (RED, tracked)):
        for index in range(count):
            player_id = f"{team}-{index}"
            players[player_id] = {"team": team, "name": player_id}
            alive = index < (blue_alive if team == BLUE else red_alive)
            positions.append([0, player_id, index, 0, alive])
    return {
        "game_id": f"{year}-{lead}-{blue_alive}-{red_alive}-{len(events or [])}",
        "date": f"{year}-06-01",
        "length": length,
        "teams": {BLUE: {"name": "Blue", "side": "blue"}, RED: {"name": "Red", "side": "red"}},
        "players": players,
        "gold": [[0, 10000 + lead, 10000]],
        "events": events or [],
        "pos": positions,
    }


def test_baron_spawn_respawn_and_forward_outcome_use_only_available_information():
    record = game(
        length=1960,
        events=[{"t": 1650, "kind": "baron", "team": RED}],
    )

    moments = baron_moments([record])

    seconds = [moment["t"] for moment in moments]
    assert 1470 not in seconds
    assert 1500 in seconds
    assert 1650 not in seconds
    assert 2010 not in seconds
    assert moments[0]["outcome"] == "nobody"

    record["length"] = 2100
    record["events"].append({"t": 2040, "kind": "baron", "team": RED})
    moments = baron_moments([record])
    assert any(moment["t"] == 2010 and moment["outcome"] == "opponent" for moment in moments)


def test_2026_spawn_is_20_minutes_and_wrong_roster_is_skipped():
    current = game(year=2026, length=1320)
    incomplete = game(year=2025, length=1800, tracked=4)

    moments = baron_moments([current, incomplete])

    assert [moment["t"] for moment in moments if moment["game_id"] == current["game_id"]][:2] == [1200, 1230]
    assert all(moment["game_id"] != incomplete["game_id"] for moment in moments)


def test_respawn_sampling_starts_at_six_minutes_after_an_off_grid_kill():
    record = game(length=2200, events=[{"t": 1645, "kind": "baron", "team": RED}])

    moments = baron_moments([record])
    after_respawn = [moment["t"] for moment in moments if moment["t"] >= 2000]

    assert after_respawn[:2] == [2005, 2035]


def test_snapshot_reports_lead_alive_counts_and_first_forward_take():
    record = game(
        length=1650,
        events=[{"t": 1530, "kind": "baron", "team": BLUE}],
        blue_alive=4,
        red_alive=5,
    )

    moment = next(moment for moment in baron_moments([record]) if moment["t"] == 1500)

    assert moment["headcount"] == "4v5"
    assert moment["minute"] == 25
    assert moment["lead"] == 3000
    assert moment["outcome"] == "leader"


def test_one_baron_covering_two_moments_counts_once_as_a_baron():
    record = game(
        length=1650,
        events=[{"t": 1560, "kind": "baron", "team": RED}],
        blue_alive=4,
    )

    summary = analyze_baron([record], bootstrap_resamples=20)["headcounts"]["4v5"]

    assert summary["moments"] == 2
    assert summary["opponent_takes"] == 2
    assert summary["opponent_barons"] == 1


def test_kill_event_changes_alive_count_until_a_later_live_position():
    record = game(length=1650, events=[{"t": 1510, "kind": "kill", "victim": "blue-0"}])

    moments = baron_moments([record])
    assert next(moment for moment in moments if moment["t"] == 1530)["alive_for"] == 4

    record["pos"].append([1520, "blue-0", 0, 0, True])
    moments = baron_moments([record])
    assert next(moment for moment in moments if moment["t"] == 1530)["alive_for"] == 5

    record["events"] = [
        {"t": 1510, "kind": "kill", "victim": "blue-0"},
        {"t": 1520, "kind": "respawn", "player": "blue-0"},
    ]
    moments = baron_moments([record])
    assert next(moment for moment in moments if moment["t"] == 1530)["alive_for"] == 5


def test_mantel_haenszel_ratio_is_the_risk_ratio_not_the_odds_ratio():
    counts = {
        "one stratum": {
            "4v5_opponent": 2,
            "4v5_other": 8,
            "5v5_opponent": 1,
            "5v5_other": 19,
        },
    }

    risk_ratio = (2 * 20 / 30) / (1 * 10 / 30)
    odds_ratio = (2 * 19) / (8 * 1)

    assert risk_ratio == 4
    assert odds_ratio == 4.75
    assert risk_ratio != odds_ratio
    assert _mh_risk_ratio(counts) == risk_ratio


def test_headcount_summaries_and_game_clustered_adjustment():
    games = []
    for number in range(12):
        games.append(game(length=1900, blue_alive=4 if number % 2 == 0 else 5, red_alive=5))
        games.append(game(length=1900, blue_alive=5, red_alive=4))
    for number, record in enumerate(games):
        record["game_id"] = f"match-{number}"

    result = analyze_baron(games, bootstrap_resamples=20, seed=41)

    assert result["headcounts"]["4v5"]["moments"] > 0
    assert result["headcounts"]["4v5"]["games"] == 6
    assert "opponent_barons" in result["headcounts"]["4v5"]
    assert result["headcounts"]["5v4"]["games"] == 12
    assert result["adjusted"]["resamples"] == 20
    assert result["adjusted"]["seed"] == 41
    assert result["by_season"]
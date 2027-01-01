from nothrow.episodes import analyze_episodes, find_episodes


BLUE = "blue"
RED = "red"


def game(events=None, year=2025, length=1800, alive_at_start=5, game_id="match-1"):
    players = {}
    positions = []
    for team, count in ((BLUE, alive_at_start), (RED, 5)):
        for index in range(5):
            player_id = f"{team}-{index}"
            players[player_id] = {"team": team, "name": player_id}
            positions.append([0, player_id, index, 0, index < count])
    return {
        "game_id": game_id,
        "date": f"{year}-06-01",
        "length": length,
        "teams": {BLUE: {"name": "Blue", "side": "blue"}, RED: {"name": "Red", "side": "red"}},
        "players": players,
        "gold": [[0, 13000, 10000]],
        "events": list(events or []),
        "pos": positions,
        "winner": BLUE,
    }


def kill(second, victim):
    return {"t": second, "kind": "kill", "victim": victim}


def baron(second, team):
    return {"t": second, "kind": "baron", "team": team}


def test_second_group_includes_19_and_20_seconds_but_not_21():
    for second, expected in ((19, "second"), (20, "second"), (21, "alone")):
        record = game([kill(1500, "blue-0"), kill(1500 + second, "blue-1")])

        episodes = find_episodes([record])

        assert len(episodes) == 1
        assert episodes[0]["group"] == expected


def test_deaths_in_the_same_second_as_the_first_count_in_the_group():
    traded = game([kill(1500, "red-0"), kill(1500, "blue-0")], game_id="traded")
    listed_after = game([kill(1500, "blue-0"), kill(1500, "red-0")], game_id="listed-after")
    both = game([kill(1500, "blue-0"), kill(1500, "blue-1")], game_id="both")
    mixed = game([kill(1500, "red-0"), kill(1500, "blue-0"), kill(1504, "blue-1")], game_id="mixed")

    episodes = {episode["game_id"]: episode for episode in find_episodes([traded, listed_after, both, mixed])}

    assert {key: value["group"] for key, value in episodes.items()} == {
        "traded": "traded", "listed-after": "traded", "both": "second", "mixed": "second",
    }
    assert episodes["traded"]["trade_at"] == 1500
    assert episodes["both"]["second_death_at"] == 1500
    assert episodes["mixed"]["opponent_lost_too"] is True
    assert episodes["both"]["opponent_lost_too"] is False


def test_baron_taken_at_20_seconds_excludes_episode_but_21_seconds_counts_result():
    at_twenty = game([kill(1500, "blue-0"), baron(1520, RED)])
    at_twenty_one = game([kill(1500, "blue-0"), baron(1521, RED)], game_id="match-2")

    episodes = find_episodes([at_twenty, at_twenty_one])

    assert [episode["game_id"] for episode in episodes] == ["match-2"]
    assert episodes[0]["outcome"] == "opponent"
    assert episodes[0]["taken_at"] == 1521


def test_result_window_includes_80_seconds_but_not_81():
    at_eighty = game([kill(1500, "blue-0"), baron(1580, RED)], game_id="at-eighty")
    at_eighty_one = game([kill(1500, "blue-0"), baron(1581, RED)], game_id="at-eighty-one")

    episodes = find_episodes([at_eighty, at_eighty_one])

    assert [(episode["game_id"], episode["outcome"]) for episode in episodes] == [
        ("at-eighty", "opponent"),
        ("at-eighty-one", "nobody"),
    ]


def test_opponent_death_is_traded_unless_leader_has_a_second_death():
    traded = game([kill(1500, "blue-0"), kill(1510, "red-0")])
    second_precedes_trade = game(
        [kill(1500, "blue-0"), kill(1510, "red-0"), kill(1520, "blue-1")],
        game_id="match-2",
    )

    episodes = find_episodes([traded, second_precedes_trade])

    assert [episode["group"] for episode in episodes] == ["traded", "second"]
    assert episodes[0]["trade_at"] == 1510
    assert episodes[1]["second_death_at"] == 1520


def test_episode_starts_60_seconds_apart_keep_only_the_first():
    record = game(
        [kill(1500, "blue-0"), {"t": 1510, "kind": "respawn", "player": "blue-0"}, kill(1560, "blue-1")]
    )

    episodes = find_episodes([record])

    assert [episode["t"] for episode in episodes] == [1500]


def test_baron_must_be_up_all_ten_must_be_alive_and_game_needs_90_seconds():
    baron_down = game([baron(1510, RED), kill(1530, "blue-0")], year=2026)
    nine_alive = game([kill(1500, "blue-0")], alive_at_start=4, game_id="nine-alive")
    ends_early = game([kill(1500, "blue-0")], length=1589, game_id="early")
    ends_at_boundary = game([kill(1500, "blue-0")], length=1590, game_id="boundary")

    episodes = find_episodes([baron_down, nine_alive, ends_early, ends_at_boundary])

    assert [episode["game_id"] for episode in episodes] == ["boundary"]


def test_2026_baron_spawn_is_20_minutes_and_returns_360_seconds_after_a_take():
    before_spawn = game([kill(1199, "blue-0")], year=2026, game_id="before-spawn")
    at_spawn = game([kill(1200, "blue-0")], year=2026, game_id="at-spawn")
    before_respawn = game(
        [baron(1200, RED), kill(1559, "blue-0")], year=2026, game_id="before-respawn"
    )
    at_respawn = game(
        [baron(1200, RED), kill(1560, "blue-0")], year=2026, game_id="at-respawn"
    )

    episodes = find_episodes([before_spawn, at_spawn, before_respawn, at_respawn])

    assert [episode["game_id"] for episode in episodes] == ["at-spawn", "at-respawn"]


def test_life_sign_must_be_more_than_three_seconds_after_a_kill():
    still_dead = game([kill(1500, "blue-0")], game_id="still-dead")
    still_dead["pos"].append([1503, "blue-0", 0, 0, True])
    still_dead["events"] = [kill(1500, "blue-0"), kill(1590, "blue-1")]
    alive_again = game([kill(1500, "blue-0"), kill(1590, "blue-1")], game_id="alive-again")
    alive_again["pos"].append([1504, "blue-0", 0, 0, True])

    episodes = find_episodes([still_dead, alive_again])

    assert [episode["t"] for episode in episodes if episode["game_id"] == "still-dead"] == [1500]
    assert [episode["t"] for episode in episodes if episode["game_id"] == "alive-again"] == [1500, 1590]
    assert episodes[0]["respawn_seconds_left"][0]["seconds"] is None
    assert episodes[1]["respawn_seconds_left"][0]["seconds"] == 0


def test_analysis_reports_episode_counts_by_season_lead_time_and_team():
    records = [
        game([kill(1500, "blue-0"), kill(1510, "blue-1"), kill(1515, "red-0"), baron(1521, RED)], game_id="opponent-take"),
        game([kill(1500, "blue-0"), kill(1510, "blue-1"), baron(1521, BLUE)], game_id="second-leader-take"),
        game([kill(1500, "blue-0"), kill(1510, "red-0"), baron(1521, RED)], game_id="traded-opponent-take"),
        game([kill(1500, "blue-0"), baron(1521, BLUE)], game_id="alone-leader-take"),
    ]

    result = analyze_episodes(records, bootstrap_resamples=20, seed=31)

    assert result["summary"]["episodes"] == 4
    assert result["summary"]["second"] == 2
    assert result["summary"]["traded"] == 1
    assert result["summary"]["alone"] == 1
    assert result["summary"]["opponent_takes"] == 2
    assert result["summary"]["leader_takes"] == 2
    assert result["summary"]["games_won"] == 4
    assert result["summary"]["games"] == 4
    assert result["by_group"]["second"]["episodes"] == 2
    assert result["by_group"]["second"]["opponent_takes"] == 1
    assert result["by_group"]["second"]["leader_takes"] == 1
    assert result["by_group"]["second"]["opponent_rate"] == 0.5
    assert result["by_group"]["traded"]["opponent_takes"] == 1
    assert result["by_group"]["alone"]["leader_takes"] == 1
    compared = next(
        cell for cell in result["comparison_cells"]
        if cell["time_band"] == "25 to 30" and cell["lead_band"] == "2,000-3,999"
    )
    assert compared["second"]["episodes"] == 2
    assert compared["no_second"]["episodes"] == 2
    assert result["by_season"]["2025"]["episodes"] == 4
    assert result["by_season"]["2025"]["adjusted"]["ratio"] == 1.0
    assert result["by_season"]["2025"]["by_group"]["second"]["episodes"] == 2
    assert result["by_season"]["2025"]["by_group"]["second"]["opponent_lost_too"] == 1
    assert result["by_group"]["second"]["opponent_lost_too"] == 1
    cell = next(cell for cell in result["cells"] if cell["season"] == 2025 and cell["episodes"])
    assert cell["lead_band"] == "2,000-3,999"
    assert cell["time_band"] == "25 to 30"
    assert result["by_team"][BLUE]["episodes"] == 4
    assert len(result["by_team"][BLUE]["cells"]) == 1
    team_cell = next(cell for cell in result["by_team"][BLUE]["cells"] if cell["episodes"])
    assert team_cell["team"] == BLUE
    assert team_cell["games"] == 4
    assert result["adjusted"]["ratio"] == 1.0
    assert result["adjusted"]["lower"] is not None
    assert result["adjusted"]["upper"] is not None
    assert result["adjusted"]["resamples"] == 20
    assert result["adjusted"]["seed"] == 31


def test_group_counts_are_available_in_every_band_season_and_team_summary():
    records = [
        game([kill(1500, "blue-0"), kill(1510, "blue-1"), baron(1521, RED)], game_id="second-opponent"),
        game([kill(1500, "blue-0"), kill(1510, "blue-1"), baron(1521, BLUE)], game_id="second-leader"),
        game([kill(1500, "blue-0"), kill(1510, "red-0"), baron(1521, RED)], game_id="traded-opponent"),
        game([kill(1500, "blue-0"), baron(1521, BLUE)], game_id="alone-leader"),
    ]

    result = analyze_episodes(records, bootstrap_resamples=20, seed=31)
    expected = {
        "second": {"episodes": 2, "opponent_takes": 1, "leader_takes": 1, "games_won": 2},
        "traded": {"episodes": 1, "opponent_takes": 1, "leader_takes": 0, "games_won": 1},
        "alone": {"episodes": 1, "opponent_takes": 0, "leader_takes": 1, "games_won": 1},
    }
    populated = result["cells"][0]

    summaries = [
        result["by_team"][BLUE],
        result["by_season"]["2025"],
        result["by_time_band"]["25 to 30"],
        result["by_lead_band"]["2,000-3,999"],
        populated,
    ]
    for summary in summaries:
        for group, counts in expected.items():
            assert {key: summary["by_group"][group][key] for key in counts} == counts
    assert result["by_team"][BLUE]["cells"] == [populated | {"team": BLUE}]


def test_games_won_counts_matches_once_when_a_group_has_repeated_episodes():
    record = game([
        kill(1500, "blue-0"),
        {"t": 1600, "kind": "respawn", "player": "blue-0"},
        kill(1700, "blue-1"),
    ])

    result = analyze_episodes([record], bootstrap_resamples=20, seed=31)

    assert result["by_group"]["alone"]["episodes"] == 2
    assert result["by_group"]["alone"]["games"] == 1
    assert result["by_group"]["alone"]["games_won"] == 1
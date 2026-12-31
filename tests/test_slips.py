from holdlead.feed import read_series
from holdlead.proof import _game_totals
from holdlead.sample import write_sample
from holdlead.slips import find_slips, game_led, lead_at, lead_minutes, replay, team_table


BLUE = "blue-id"
RED = "red-id"


def game(gold, length=1000, events=None, winner=BLUE, positions=None):
    players = {
        "b1": {"name": "Blue One", "team": BLUE, "champion": "Ahri"},
        "b2": {"name": "Blue Two", "team": BLUE, "champion": "Lux"},
        "b3": {"name": "Blue Three", "team": BLUE, "champion": "Jinx"},
        "r1": {"name": "Red One", "team": RED, "champion": "Garen"},
    }
    return {
        "teams": {BLUE: {"name": "Blue Team", "side": "blue"}, RED: {"name": "Red Team", "side": "red"}},
        "players": players,
        "winner": winner,
        "length": length,
        "gold": gold,
        "events": events or [],
        "pos": positions or [],
    }


def gold_at(second, lead):
    return [second, 10000 + max(lead, 0), 10000 + max(-lead, 0)]


def test_lead_at_holds_missing_gold_rows_and_handles_either_side():
    record = game([gold_at(700, 2500), gold_at(800, -1750)])

    assert lead_at(record, BLUE, 799) == 2500
    assert lead_at(record, RED, 799) == -2500
    assert lead_at(record, BLUE, 800) == -1750
    assert lead_at(record, "unknown", 800) == 0


def test_find_slips_chooses_largest_drop_then_resumes_after_window():
    record = game(
        [
            gold_at(720, 4000),
            gold_at(750, 5000),
            gold_at(810, 2000),
            gold_at(840, 1000),
            gold_at(845, 3000),
            gold_at(935, 1000),
        ],
        length=1000,
    )

    slips = find_slips(record, BLUE)

    assert [slip["start"] for slip in slips] == [750, 845]
    assert [(slip["lead_before"], slip["lead_after"], slip["lost"]) for slip in slips] == [
        (5000, 1000, 4000),
        (3000, 1000, 2000),
    ]


def test_find_slips_accepts_exact_1500_drop_at_game_end_but_not_after_it():
    record = game([gold_at(810, 2500), gold_at(900, 1000)], length=900)
    assert [slip["start"] for slip in find_slips(record, BLUE)] == [810]

    record["length"] = 899
    assert find_slips(record, BLUE) == []


def test_slip_deaths_objectives_and_kind_order():
    deaths = [
        {"t": 730, "kind": "kill", "team": RED, "victim": "b1", "at": {"x": 400, "y": 500}},
        {"t": 750, "kind": "kill", "team": RED, "victim": "b2", "at": None},
        {"t": 760, "kind": "kill", "team": RED, "victim": "b3", "at": None},
    ]
    record = game(
        [gold_at(720, 3500), gold_at(810, 1000)],
        events=deaths + [{"t": 770, "kind": "baron", "team": RED, "by": "Red One"}],
        winner=RED,
    )

    slip = find_slips(record, BLUE)[0]
    assert slip["kind"] == "fight"
    assert slip["won"] is False
    assert slip["deaths"] == [
        {"t": 730, "name": "Blue One", "champion": "Ahri", "at": {"x": 400, "y": 500}},
        {"t": 750, "name": "Blue Two", "champion": "Lux", "at": None},
        {"t": 760, "name": "Blue Three", "champion": "Jinx", "at": None},
    ]
    assert slip["taken"] == [{"t": 770, "kind": "baron", "by": "Red One"}]

    record["events"] = [deaths[0], {"t": 770, "kind": "dragon", "team": RED}]
    assert find_slips(record, BLUE)[0]["kind"] == "caught-objective"
    record["events"] = [deaths[0], {"t": 770, "kind": "tower", "team": RED, "tower": "blue-turret-top-1"}]
    assert find_slips(record, BLUE)[0]["kind"] == "caught"
    record["events"] = [{"t": 770, "kind": "elder", "team": RED}]
    assert find_slips(record, BLUE)[0]["kind"] == "objective"
    record["events"] = [{"t": 770, "kind": "tower", "team": RED, "tower": "blue-turret-top-1"}]
    assert find_slips(record, BLUE)[0]["kind"] == "map"


def test_elder_and_normal_dragon_at_same_second_are_counted_once_as_elder():
    record = game(
        [gold_at(720, 3500), gold_at(810, 1000)],
        events=[
            {"t": 770, "kind": "dragon", "team": RED},
            {"t": 770, "kind": "elder", "team": RED},
        ],
    )

    assert find_slips(record, BLUE)[0]["taken"] == [{"t": 770, "kind": "elder"}]


def test_lead_minutes_counts_threshold_time_and_never_leading_team_has_zero():
    record = game([gold_at(720, 2000), gold_at(780, 1500)], length=900)

    assert lead_minutes(record, BLUE) == 1
    assert lead_minutes(record, RED) == 0


def test_lead_minutes_stops_when_a_slip_can_no_longer_start():
    record = game([gold_at(720, 2500)], length=1000)

    assert lead_minutes(record, BLUE) == 190 / 60


def test_led_game_counts_a_full_minute_only_inside_the_last_ninety_seconds():
    record = game([gold_at(720, 0), gold_at(930, 2500)], length=1000, winner=RED)

    row = next(item for item in team_table([record]) if item["team"] == BLUE)
    proof_totals, _ = _game_totals(record, BLUE)

    assert lead_minutes(record, BLUE) == 0
    assert game_led(record, BLUE) is True
    assert row["games_led"] == row["led_lost"] == 1
    assert row["led_games_by_slips"] == {
        "won": {"0": 0, "1": 0, "2+": 0},
        "lost": {"0": 1, "1": 0, "2+": 0},
    }
    assert proof_totals["games_led"] == proof_totals["led_lost"] == 1
    assert proof_totals["led_games_by_slips"] == {"0": 1, "1": 0, "2+": 0}


def test_team_table_summarizes_invented_sample_by_team_and_kind(tmp_path):
    write_sample(tmp_path)
    games = [record for path in sorted(tmp_path.glob("*.jsonl")) for record in read_series(path)]

    rows = team_table(games)
    by_team = {row["team"]: row for row in rows}

    assert by_team["team-northgate"]["games_led"] > 0
    assert by_team["team-harbor-five"]["games_led"] > 0
    assert by_team["team-northgate"]["kinds"].keys() == {"fight", "caught-objective", "caught", "objective", "map"}
    assert by_team["team-northgate"]["kind_outcomes"]["fight"]["games"] > 0
    assert by_team["team-northgate"]["kind_outcomes"]["fight"]["games_lost"] <= by_team["team-northgate"]["kind_outcomes"]["fight"]["games"]
    assert by_team["league"]["games"] == sum(row["games"] for team_id, row in by_team.items() if team_id != "league")


def test_team_table_buckets_led_games_by_slips_and_outcome():
    games = [
        game([gold_at(720, 2500)], length=900, winner=BLUE),
        game([gold_at(720, 3500), gold_at(810, 1000)], length=900, winner=RED),
        game(
            [gold_at(720, 3500), gold_at(810, 1000), gold_at(815, 3500), gold_at(905, 1000)],
            length=1000,
            winner=BLUE,
        ),
    ]

    row = next(item for item in team_table(games) if item["team"] == BLUE)

    assert row["games_led"] == 3
    assert row["led_lost"] == 1
    assert row["led_games_by_slips"] == {
        "won": {"0": 1, "1": 0, "2+": 1},
        "lost": {"0": 0, "1": 1, "2+": 0},
    }


def test_team_table_counts_kind_games_once_and_tracks_losses(monkeypatch):
    import holdlead.slips as slip_module

    games = [
        game([], winner=RED),
        game([], winner=BLUE),
    ]
    slip_results = {
        id(games[0]): [
            {"kind": "fight", "lost": 2000},
            {"kind": "fight", "lost": 1500},
            {"kind": "caught", "lost": 1800},
        ],
        id(games[1]): [{"kind": "fight", "lost": 1700}],
    }
    monkeypatch.setattr(slip_module, "find_slips", lambda record, team: slip_results[id(record)] if team == BLUE else [])

    row = next(item for item in team_table(games) if item["team"] == BLUE)

    assert row["kind_outcomes"]["fight"] == {
        "slips": 3, "games": 2, "games_lost": 1, "loss_share": 0.5,
    }
    assert row["kind_outcomes"]["caught"] == {
        "slips": 1, "games": 1, "games_lost": 1, "loss_share": 1.0,
    }


def test_replay_interpolates_positions_and_includes_events():
    record = game(
        [gold_at(700, 2400), gold_at(720, 2100)],
        length=810,
        events=[{"t": 720, "kind": "baron", "team": RED}],
        positions=[[700, "b1", 100, 100, True], [718, "b1", 1900, 2100, False]],
    )
    slip = {"start": 720}

    frames = replay(record, slip)

    assert frames[0]["t"] == 705
    assert frames[-1]["t"] == 820
    assert len(frames) == 40
    frame = next(frame for frame in frames if frame["t"] == 714)
    assert frame["players"]["b1"] == {"x": 1500, "y": 1650, "alive": True}
    event_frame = next(frame for frame in frames if frame["t"] == 720)
    assert event_frame["events"] == [{"t": 720, "kind": "baron", "team": RED}]
    assert set(event_frame["gold"]) == {BLUE, RED}
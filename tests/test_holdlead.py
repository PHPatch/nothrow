import json
import time
from pathlib import Path

import zstandard

from holdlead.feed import _merge_partial, read_series
from holdlead.ingest import main
from holdlead.sample import write_sample


def player(player_id, name, team_id, x, y, champion="Aatrox", alive=True):
    return {
        "id": player_id,
        "name": name,
        "teamId": team_id,
        "character": {"name": champion},
        "position": {"x": x, "y": y},
        "alive": alive,
    }


def team(team_id, name, side, gold, players):
    return {
        "id": team_id,
        "name": name,
        "side": side,
        "totalMoneyEarned": gold,
        "players": players,
    }


def state(game_id, clock, teams):
    game = {"id": game_id, "sequenceNumber": int(game_id[-1]), "teams": teams}
    if clock is not None:
        game["clock"] = {"currentSeconds": clock}
    return {"games": [game]}


def envelope(series_id, event_type, game_state=None, actor=None, target=None, date="2025-04-03T12:00:00Z"):
    event = {"type": event_type}
    if game_state is not None:
        event["seriesState"] = game_state
    if actor is not None:
        event["actor"] = actor
    if target is not None:
        event["target"] = target
    return {"occurredAt": date, "seriesId": series_id, "events": [event]}


def write_feed(path, envelopes):
    path.write_text("".join(json.dumps(item) + "\n" for item in envelopes), encoding="utf-8")


def two_teams(gold_blue=5000, gold_red=4500):
    return [
        team("blue-id", "Blue Team", "blue", gold_blue, [player("b1", "Blue One", "blue-id", 1000, 1000)]),
        team("red-id", "Red Team", "red", gold_red, [player("r1", "Red One", "red-id", 14000, 14000)]),
    ]


def test_read_series_merges_partial_states_and_keeps_games_separate(tmp_path):
    path = tmp_path / "series.jsonl"
    first = state("game-1", 900, two_teams())
    partial_game = {
        "id": "game-1",
        "teams": [{"id": "blue-id", "totalMoneyEarned": 6100, "players": [{"id": "b1", "position": {"x": 1100}}]}],
    }
    second = state("game-2", 1000, two_teams(7000, 6800))
    write_feed(
        path,
        [
            envelope("series-1", "series-started-game", first),
            envelope("series-1", "game-state-updated", {"games": [partial_game]}),
            envelope("series-1", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
            envelope("series-1", "series-started-game", second),
            envelope("series-1", "team-won-game", actor={"id": "red-id"}, target={"id": "game-2"}),
        ],
    )

    games = read_series(path)

    assert [game["game_id"] for game in games] == ["game-1", "game-2"]
    first_game = games[0]
    assert first_game["series_id"] == "series-1"
    assert first_game["number"] == 1
    assert first_game["date"] == "2025-04-03"
    assert first_game["winner"] == "blue-id"
    assert first_game["length"] == 900
    assert first_game["teams"]["blue-id"] == {"name": "Blue Team", "side": "blue"}
    assert first_game["players"]["b1"] == {"name": "Blue One", "team": "blue-id", "champion": "Aatrox"}
    assert first_game["gold"] == [[900, 6100, 4500]]
    assert [row for row in first_game["pos"] if row[1] == "b1"] == [
        [900, "b1", 1000, 1000, True],
        [900, "b1", 1100, 1000, True],
    ]
    assert games[1]["winner"] == "red-id"
    assert games[1]["length"] == 1000


def test_read_series_drops_unplayed_eleventh_player_and_trims_names(tmp_path):
    teams = two_teams()
    teams[0]["players"][0]["name"] = "  Blue One  "
    teams[0]["players"].extend(player(f"b{index}", f"Blue {index}", "blue-id", 1000, 1000) for index in range(2, 6))
    teams[1]["players"].extend(player(f"r{index}", f"Red {index}", "red-id", 14000, 14000) for index in range(2, 6))
    teams[0]["players"].append(player("sub", "  Substitute  ", "blue-id", None, None, champion=""))
    path = tmp_path / "extra-player.jsonl"
    write_feed(path, [
        envelope("series-extra", "series-started-game", state("game-1", 900, teams)),
        envelope("series-extra", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
    ])

    record = read_series(path)[0]

    assert len(record["players"]) == 10
    assert record["players"]["b1"]["name"] == "Blue One"
    assert "sub" not in record["players"]


def test_merge_partial_large_game_is_in_place_and_finishes_quickly():
    state = {
        "structures": [{"id": f"structure-{index}", **{f"field-{field}": "x" * 120 for field in range(20)}} for index in range(30)],
        "neutralCamps": [{"id": f"camp-{index}", **{f"field-{field}": "x" * 120 for field in range(20)}} for index in range(18)],
        "players": [
            {"id": f"player-{index}", **{f"field-{field}": "x" * 250 for field in range(40)}}
            for index in range(10)
        ],
    }
    structures = state["structures"]
    players = state["players"]
    player = players[0]

    started = time.perf_counter()
    for event_number in range(1000):
        _merge_partial(state, {"players": [{"id": "player-0", "lastEvent": event_number}]})
    elapsed = time.perf_counter() - started

    assert state["structures"] is structures
    assert state["players"] is players
    assert state["players"][0] is player
    assert player["lastEvent"] == 999
    assert len(state["neutralCamps"]) == 18
    assert elapsed < 3


def test_sample_series_csv_is_read_during_ingest(tmp_path):
    write_sample(tmp_path)

    assert (tmp_path / "series.csv").is_file()
    game = read_series(tmp_path / "events_sample-01_grid.jsonl")[0]

    assert game["event"] == "LCS"
    assert game["stage"] == "Playoffs"


def test_elder_and_normal_dragon_at_same_second_are_one_elder_event(tmp_path):
    path = tmp_path / "elder.jsonl"
    first = state("game-1", 1200, two_teams())
    elder = {"type": "player-completed-slayElderDragon", "actor": {"id": "b1", "state": {"teamId": "blue-id"}}}
    dragon = {"type": "player-completed-slayDragon", "actor": {"id": "b1", "state": {"teamId": "blue-id"}}}
    winner = {"type": "team-won-game", "actor": {"id": "blue-id"}, "target": {"id": "game-1"}}
    write_feed(path, [
        {"occurredAt": "2025-04-03T12:00:00Z", "seriesId": "series-1", "events": [{"type": "series-started-game", "seriesState": first}]},
        {"occurredAt": "2025-04-03T12:20:00Z", "seriesId": "series-1", "events": [elder, dragon]},
        {"occurredAt": "2025-04-03T12:20:01Z", "seriesId": "series-1", "events": [winner]},
    ])

    game = read_series(path)[0]

    assert [event["kind"] for event in game["events"]] == ["elder"]


def test_read_series_records_each_players_first_known_position(tmp_path):
    path = tmp_path / "first-position.jsonl"
    write_feed(
        path,
        [
            envelope("series-position", "series-started-game", state("game-1", 900, two_teams())),
            envelope("series-position", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
        ],
    )

    game = read_series(path)[0]

    assert game["pos"] == [
        [900, "b1", 1000, 1000, True],
        [900, "r1", 14000, 14000, True],
    ]


def test_read_series_records_player_respawns_for_alive_snapshots(tmp_path):
    path = tmp_path / "respawn.jsonl"
    write_feed(path, [
        envelope("series-respawn", "series-started-game", state("game-1", 1500, two_teams())),
        envelope(
            "series-respawn",
            "game-respawned-player",
            state("game-1", 1510, two_teams()),
            target={"id": "b1"},
            date="2025-04-03T12:25:10Z",
        ),
        envelope("series-respawn", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}, date="2025-04-03T12:25:30Z"),
    ])

    game = read_series(path)[0]

    assert {"t": 1510, "kind": "respawn", "player": "b1"} in game["events"]


def test_pause_keeps_game_clock_stopped_for_events_without_a_clock(tmp_path):
    path = tmp_path / "paused.jsonl"
    game_state = state("game-1", 900, two_teams())
    write_feed(
        path,
        [
            envelope("series-pause", "game-state", game_state, date="2025-04-03T12:00:00Z"),
            envelope("series-pause", "game-state", state("game-1", 900, two_teams()), date="2025-04-03T12:01:00Z"),
            envelope(
                "series-pause",
                "player-killed-player",
                actor={"id": "b1", "state": {"name": "Blue One", "teamId": "blue-id"}},
                target={"id": "r1", "state": {"name": "Red One", "teamId": "red-id", "game": {"position": {"x": 14000, "y": 14000}}}},
                date="2025-04-03T12:01:00Z",
            ),
            envelope(
                "series-pause",
                "team-won-game",
                actor={"id": "blue-id"},
                target={"id": "game-1"},
                date="2025-04-03T12:02:00Z",
            ),
        ],
    )

    game = read_series(path)[0]

    assert game["length"] == 900
    assert game["events"] == [
        {"t": 900, "kind": "kill", "team": "blue-id", "killer": "b1", "victim": "r1", "at": {"x": 14000, "y": 14000}}
    ]


def test_invalid_series_and_short_or_unfinished_games_are_dropped(tmp_path):
    path = tmp_path / "filtered.jsonl"
    invalid_game = state("game-1", 1200, two_teams())
    short_game = state("game-2", 899, two_teams())
    unfinished_game = state("game-3", 1200, two_teams())
    write_feed(
        path,
        [
            envelope("invalid-series", "series-started-game", invalid_game),
            envelope("invalid-series", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
            envelope("invalid-series", "grid-invalidated-series"),
            envelope("short-series", "series-started-game", short_game),
            envelope("short-series", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-2"}),
            envelope("unfinished-series", "series-started-game", unfinished_game),
        ],
    )

    assert read_series(path) == []


def test_last_series_validity_event_controls_filtering(tmp_path):
    path = tmp_path / "validity.jsonl"
    write_feed(
        path,
        [
            envelope("series-validity", "series-started-game", state("game-1", 1000, two_teams())),
            envelope("series-validity", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
            envelope("series-validity", "grid-invalidated-series"),
            envelope("series-validity", "grid-validated-series"),
        ],
    )

    assert [game["game_id"] for game in read_series(path)] == ["game-1"]


def test_tower_uses_taking_team_and_secondary_dragon_events_are_ignored(tmp_path):
    path = tmp_path / "objectives.jsonl"
    write_feed(
        path,
        [
            envelope("series-obj", "series-started-game", state("game-1", 1200, two_teams())),
            envelope(
                "series-obj",
                "team-destroyed-tower",
                target={"id": "blue-turret-bot-1"},
            ),
            envelope(
                "series-obj",
                "player-completed-slayDragon",
                actor={"id": "r1", "state": {"name": "Red One", "teamId": "red-id"}},
            ),
            envelope(
                "series-obj",
                "player-completed-slayCloudDrake",
                actor={"id": "r1", "state": {"name": "Red One", "teamId": "red-id"}},
            ),
            envelope("series-obj", "team-won-game", actor={"id": "red-id"}, target={"id": "game-1"}),
        ],
    )

    game = read_series(path)[0]

    assert game["events"] == [
        {"t": 1200, "kind": "tower", "team": "red-id", "tower": "blue-turret-bot-1"},
        {"t": 1200, "kind": "dragon", "team": "red-id", "by": "Red One"},
    ]


def test_sample_is_deterministic_and_has_sixty_series_for_eight_teams(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"

    write_sample(first)
    write_sample(second)

    first_files = sorted(first.glob("*.jsonl"))
    second_files = sorted(second.glob("*.jsonl"))
    assert len(first_files) == len(second_files) == 60
    assert [path.read_bytes() for path in first_files] == [path.read_bytes() for path in second_files]
    series_records = [game for path in first_files for game in read_series(path)]
    assert len(series_records) == 120
    assert all(1380 <= game["length"] <= 1680 for game in series_records)
    assert {team_info["name"] for game in series_records for team_info in game["teams"].values()} == {
        "Northgate",
        "Harbor Five",
        "Stonefield",
        "Amber Vale",
        "Pinecrest",
        "Westmere",
        "Silvermere",
        "Redwood",
    }
    assert all(len(game["players"]) == 10 for game in series_records)
    lead_counts = {
        team_id: sum(_has_slip(game, team_id) for game in series_records if team_id in game["teams"])
        for team_id in {team for game in series_records for team in game["teams"]}
    }
    assert all(count >= 5 for count in lead_counts.values())
    dead_players = {row[1] for game in series_records for row in game["pos"] if not row[4]}
    assert dead_players
    assert any(row[1] in dead_players and row[4] for game in series_records for row in game["pos"])
    paused = [json.loads(line) for line in (first / "events_sample-06_grid.jsonl").read_text().splitlines()]
    clock_values = [
        event["seriesState"]["games"][0]["clock"]["currentSeconds"]
        for row in paused for event in row["events"]
        if event["seriesState"] and event["seriesState"]["games"][0]["id"] == "sample-game-06-1"
    ]
    assert clock_values.count(900) == 3


def test_read_series_streams_zstandard_jsonl(tmp_path):
    path = tmp_path / "series.jsonl.zst"
    payload = "\n".join(
        json.dumps(item)
        for item in [
            envelope("series-zst", "series-started-game", state("game-1", 900, two_teams())),
            envelope("series-zst", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
        ]
    ) + "\n"
    path.write_bytes(zstandard.ZstdCompressor().compress(payload.encode("utf-8")))

    assert read_series(path)[0]["game_id"] == "game-1"


def _has_slip(game, team_id):
    side = game["teams"][team_id]["side"]
    rows = []
    for second, blue_gold, red_gold in game["gold"]:
        if second >= 12 * 60:
            lead = blue_gold - red_gold
            rows.append((second, lead if side == "blue" else -lead))
    return any(
        lead >= 2000 and any(second < later <= second + 90 and lead - later_lead >= 1500 for later, later_lead in rows)
        for second, lead in rows
    )


def test_ingest_cli_writes_one_json_record_per_line(tmp_path, monkeypatch, capsys):
    source = tmp_path / "data" / "lol"
    source.mkdir(parents=True)
    write_feed(
        source / "events_series_grid.jsonl",
        [
            envelope("series-cli", "series-started-game", state("game-1", 1000, two_teams())),
            envelope("series-cli", "team-won-game", actor={"id": "blue-id"}, target={"id": "game-1"}),
        ],
    )
    monkeypatch.chdir(tmp_path)

    assert main(["--data", str(tmp_path / "data")]) == 0

    output = Path("cache/games.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(output) == 1
    assert json.loads(output[0])["game_id"] == "game-1"
    assert "1 game" in capsys.readouterr().out
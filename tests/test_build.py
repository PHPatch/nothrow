import json
import subprocess
import time
from pathlib import Path

import pytest

import holdlead.build as build_module
from holdlead.build import TEAM_FILE_LIMIT, _baron_film, _baron_headcounts, _compact_frames, _lead_slip_cells, _league_codes, _period_summary, _read_games, _slip_text, _validate_replay_frames, build_data
from holdlead.feed import read_series
from holdlead.sample import write_sample
from holdlead.slips import lead_at
from holdlead.slips import team_table


ROOT = Path(__file__).resolve().parents[1]
PROOF_RESAMPLES = 64


def _contains_key(value, key):
    if isinstance(value, dict):
        return key in value or any(_contains_key(child, key) for child in value.values())
    if isinstance(value, list):
        return any(_contains_key(child, key) for child in value)
    return False


def _sample_games(directory):
    feeds = directory / "feeds"
    write_sample(feeds)
    return [game for path in sorted(feeds.glob("*.jsonl")) for game in read_series(path)]


def test_build_sample_index_and_replay_files(tmp_path, monkeypatch):
    games = _sample_games(tmp_path)
    output = tmp_path / "web" / "sample"
    encode = build_module._encode

    def encode_without_private_games(data):
        assert not _contains_key(data, "_game")
        return encode(data)

    monkeypatch.setattr(build_module, "_encode", encode_without_private_games)

    index = build_data(games, output, minimum_games_led=5, invented=True, resamples=PROOF_RESAMPLES)

    assert index["invented"] is True
    assert index["league"]["team"] == "league"
    assert index["proof"]["shuffles"] == PROOF_RESAMPLES
    assert index["proof"]["random_splits"] == PROOF_RESAMPLES
    assert index["proof"]["slip_rate_power"]["simulations"] == PROOF_RESAMPLES
    assert index["lessons"]["baron"]["adjusted"]["resamples"] == PROOF_RESAMPLES
    assert index["lessons"]["episodes"]["summary"]["episodes"] > 0
    assert index["lessons"]["episodes"]["adjusted"]["resamples"] == PROOF_RESAMPLES
    assert (output / "index.json").stat().st_size < 200_000
    assert all(cell["episodes"] for cell in index["lessons"]["episodes"]["cells"])
    assert all(
        cell["episodes"]
        for team in index["lessons"]["episodes"]["by_team"].values()
        for cell in team["cells"]
    )
    for group in ("second", "traded", "alone"):
        assert {"episodes", "opponent_takes", "leader_takes", "games_won"} <= index["lessons"]["episodes"]["by_group"][group].keys()
    assert "caught_adjustment" not in index["proof"]
    assert len(index["proof"]["kinds"]) == 5
    assert list(index["lessons"]["baron"]["by_time"]) == ["before 25", "25 to 30", "30 on"]
    for headcount in ("5v5", "4v5", "5v4"):
        assert index["lessons"]["baron"]["headcounts"][headcount]["moments"] >= 10
        assert index["lessons"]["baron"]["headcounts"][headcount]["games"] >= 10
    assert index["lessons"]["baron"]["headcounts"]["4v5"]["opponent_takes"] >= 10
    assert "opponent_barons" in index["lessons"]["baron"]["headcounts"]["4v5"]
    assert index["lessons"]["baron"]["headcounts"]["5v4"]["leader_takes"] >= 10
    assert index["teams"]
    expected_rows = {row["team"]: row for row in team_table(games)}
    assert all(team["games_led"] >= 5 for team in index["teams"])
    assert all("opponent_barons" in team["baron_headcounts"]["4v5"] for team in index["teams"])
    assert [team["name"] for team in index["teams"]] == sorted(team["name"] for team in index["teams"])

    northgate = next(team for team in index["teams"] if team["name"] == "Northgate")
    assert northgate["games_led"] >= 5
    northgate_data = json.loads((output / northgate["file"]).read_text(encoding="utf-8"))
    assert len(northgate_data["slips"]) == northgate["slips"]

    episode_replays = 0
    for team in index["teams"]:
        assert team["last_game"] == max(
            game["date"] for game in games if team["team"] in game["teams"]
        )
        assert team["games"] == expected_rows[team["team"]]["games"]
        path = output / team["file"]
        assert path.stat().st_size <= TEAM_FILE_LIMIT
        data = json.loads(path.read_text(encoding="utf-8"))
        assert not _contains_key(data, "_game")
        assert data["slips"] == sorted(
            data["slips"], key=lambda slip: (slip["date"] or "", slip["game"] or 0, slip["start"]), reverse=True
        )
        replay_slips = [slip for slip in data["slips"] if "frames" in slip]
        assert len(replay_slips) <= min(10, len(data["slips"]))
        for slip in data["slips"]:
            assert {"opponent", "date", "event", "game", "side", "start", "lead_before", "lead_after",
                    "lost", "kind", "deaths", "taken", "won", "text"} <= slip.keys()
            assert slip["text"].endswith(".")
            if "frames" in slip:
                assert slip["frames"]
        for clip in data["baron_film"]:
            if "frames" in clip:
                assert clip["frames"][0]["t"] == max(0, clip["taken_at"] - 15)
                assert clip["frames"][-1]["t"] == clip["taken_at"] + 15
                assert any(event["kind"] == "baron" for frame in clip["frames"] for event in frame.get("e", []))
        assert sum("frames" in clip for clip in data["baron_film"]) <= 3
        assert len(data["episodes"]) <= 4
        assert [(episode["group"], episode["outcome"]) for episode in data["episodes"]] == sorted(
            ((episode["group"], episode["outcome"]) for episode in data["episodes"]),
            key=lambda item: (0 if item == ("second", "opponent") else 1),
        )
        for episode in data["episodes"]:
            assert episode["markers"]["first_death"] == episode["t"]
            assert episode["markers"]["twenty_seconds_end"] == episode["t"] + 20
            if "frames" in episode:
                episode_replays += 1
                assert episode["frames"][0]["t"] == max(0, episode["t"] - 15)
                assert episode["frames"][-1]["t"] == (
                    episode["taken_at"] + 10 if episode["taken_at"] is not None else episode["t"] + 80
                )
        for replay_item in [*data["slips"], *data["baron_film"], *data["episodes"]]:
            if not replay_item.get("frames"):
                continue
            match = data["games"][str(replay_item["game_id"])]
            assert len(match["player_order"]) == len(match["players"]) == 10
            assert len(match["team_order"]) == len(match["teams"]) == 2
            for frame in replay_item["frames"]:
                assert len(frame["p"]) == len(match["player_order"]) == 10
                assert len(frame["g"]) == len(match["team_order"]) == 2
            assert any(frame.get("e") for frame in replay_item["frames"])

    assert episode_replays > 0
    assert index["seasons"] == sorted({int(game["date"][:4]) for game in games})


def test_cached_games_drop_unplayed_eleventh_player_and_trim_names(tmp_path):
    game = {
        "teams": {"blue": {"name": "Blue", "side": "blue"}, "red": {"name": "Red", "side": "red"}},
        "players": {
            **{f"b{index}": {"name": f" Blue {index} ", "team": "blue", "champion": "Ahri"} for index in range(5)},
            **{f"r{index}": {"name": f"Red {index}", "team": "red", "champion": "Jinx"} for index in range(5)},
            "sub": {"name": " Substitute ", "team": "blue", "champion": ""},
        },
        "pos": [[720, "sub", 1000, 1000, True]],
    }
    path = tmp_path / "games.jsonl"
    path.write_text(json.dumps(game) + "\n", encoding="utf-8")

    cached = _read_games(path)[0]

    assert len(cached["players"]) == 10
    assert cached["players"]["b0"]["name"] == "Blue 0"
    assert "sub" not in cached["players"]
    assert cached["pos"] == []


def test_period_rate_uses_only_at_risk_lead_minutes():
    record = {
        "game_id": "risk-period",
        "length": 1000,
        "teams": {"blue": {"side": "blue"}, "red": {"side": "red"}},
        "gold": [[720, 4000, 1000]],
    }

    summary = _period_summary([record], "blue")

    assert summary[0]["lead_minutes"] == 190 / 60
    assert summary[0]["rate"] == 0


def test_lead_slip_cells_count_30_second_moments_and_unique_lost_games():
    record = {
        "game_id": "slipping-game",
        "teams": {"blue": {"side": "blue"}, "red": {"side": "red"}},
        "winner": "red",
        "length": 900,
        "gold": [[720, 14000, 10000], [810, 12000, 10000]],
    }

    cells = _lead_slip_cells([record])
    cell = next(item for item in cells if item["time"] == "12-20" and item["lead"] == "3,000-4,999")

    assert cell["observations"] == 3
    assert cell["slips"] == 3
    assert cell["slip_chance"] == 1
    assert cell["slip_games"] == 1
    assert cell["games_lost"] == 1
    assert cell["loss_sample_games"] == 1
    assert cell["loss_share"] == 1


def test_sample_has_eight_teams_sixty_series_and_stays_under_one_megabyte(tmp_path):
    started = time.monotonic()
    games = _sample_games(tmp_path)
    index = build_data(games, tmp_path / "web" / "sample", minimum_games_led=5, invented=True, resamples=PROOF_RESAMPLES)
    elapsed = time.monotonic() - started

    assert elapsed < 10
    assert len(games) == 120
    assert len(index["teams"]) == 8
    assert index["proof"]["eligible_teams"] == 8
    assert len(list((tmp_path / "feeds").glob("events_*.jsonl"))) == 60
    assert sum(path.stat().st_size for path in (tmp_path / "web" / "sample").iterdir()) < 1_000_000


def test_league_codes_come_from_event_labels_in_fixed_order():
    games = [
        {"event": "LCS Spring"},
        {"event": "LTA Split"},
        {"event": "LEC Winter"},
        {"event": "LCK Summer"},
        {"event": "NotALCS event"},
    ]

    assert _league_codes(games) == ["LCK", "LEC", "LTA", "LCS"]


def test_build_empty_slip_team_and_zero_replays(tmp_path):
    blue, red = "blue", "red"
    games = []
    for number in range(2):
        games.append({
            "series_id": f"series-{number}",
            "game_id": f"game-{number}",
            "number": number + 1,
            "date": f"2025-01-0{number + 1}",
            "teams": {blue: {"name": "Blue", "side": "blue"}, red: {"name": "Red", "side": "red"}},
            "players": {},
            "winner": blue,
            "length": 900,
            "gold": [[720, 14000, 10000]],
            "events": [],
            "pos": [],
        })

    index = build_data(games, tmp_path / "data", minimum_games_led=2, replays=0, resamples=PROOF_RESAMPLES)
    team = next(row for row in index["teams"] if row["team"] == blue)
    data = json.loads((tmp_path / "data" / team["file"]).read_text(encoding="utf-8"))

    assert data["slips"] == []
    assert lead_at(games[0], blue, 720) == 4000
    assert team["games_led"] == 2


def test_build_period_slip_counts_put_exactly_twenty_minutes_in_next_period(tmp_path):
    game = {
        "teams": {"blue": {"name": "Blue", "side": "blue"}, "red": {"name": "Red", "side": "red"}},
        "players": {},
        "winner": "red",
        "length": 1500,
        "gold": [[720, 10000, 10000], [1200, 13500, 10000], [1290, 11500, 10000]],
        "events": [],
        "pos": [],
    }

    index = build_data([game], tmp_path / "data", minimum_games_led=0, replays=0, resamples=PROOF_RESAMPLES)
    blue = next(team for team in index["teams"] if team["team"] == "blue")

    assert blue["periods"] == [
        {"period": "12-20", "slips": 0, "lead_minutes": 0, "rate": 0},
        {"period": "20-25", "slips": 1, "lead_minutes": 1.5, "rate": 10 / 1.5},
        {"period": "25-30", "slips": 0, "lead_minutes": 0, "rate": 0},
        {"period": "30+", "slips": 0, "lead_minutes": 0, "rate": 0},
    ]


def test_slip_text_uses_singular_and_plural():
    assert _slip_text({"lost": 1500, "deaths": [{"name": "A"}], "taken": []}) == (
        "Lost one player. 1,500 gold in 90 seconds."
    )
    assert _slip_text({"lost": 2500, "deaths": [{}, {}], "taken": [{"kind": "baron"}]}) == (
        "Lost two players and Baron. 2,500 gold in 90 seconds."
    )
    assert _slip_text({"lost": 2000, "deaths": [{}, {}], "taken": [{"kind": "tower"}]}) == (
        "Lost two players and a tower. 2,000 gold in 90 seconds."
    )


def test_baron_film_uses_latest_sample_and_names_the_team(monkeypatch):
    monkeypatch.setattr(build_module, "replay_window", lambda *args, **kwargs: [])
    game = {
        "game_id": "baron-review",
        "teams": {
            "cloud9": {"name": "Cloud9 Kia"},
            "flyquest": {"name": "FlyQuest"},
        },
        "winner": "cloud9",
    }
    moments = [
        {"team": "cloud9", "headcount": "4v5", "outcome": "opponent", "game_id": "baron-review", "taken_at": 2116, "t": 2018, "lead": 3000},
        {"team": "cloud9", "headcount": "4v5", "outcome": "opponent", "game_id": "baron-review", "taken_at": 2116, "t": 2048, "lead": 3000},
    ]

    film = _baron_film([game], moments, "cloud9")

    assert len(film) == 1
    assert film[0]["text"] == "FlyQuest took Baron at 35:16. At 34:08 Cloud9 Kia had four alive against five."


def test_team_baron_summary_counts_distinct_takes_not_moments():
    moments = [
        {"headcount": "4v5", "game_id": "same-game", "taken_at": 1560, "outcome": "opponent"},
        {"headcount": "4v5", "game_id": "same-game", "taken_at": 1560, "outcome": "opponent"},
    ]

    summary = _baron_headcounts(moments)["4v5"]

    assert summary["moments"] == 2
    assert summary["opponent_takes"] == 2
    assert summary["opponent_barons"] == 1


def test_slips_page_and_proof_copy_keep_scope_and_counts_clear():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    core = (ROOT / "web" / "core.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'id="slip-kind-context"' in html
    assert 'name: "One down, Baron up"' in app
    assert "In all leagues, teams lost" in app
    assert 'text: `${teamName}: ${formatNumber(takes)} of ${formatNumber(episodes)} second deaths cost Baron. Watch`' in core
    assert "Held up: with one player down" in app
    assert "Did not carry over" in app
    assert "Did not hold up: how often a team lets leads slip" in app
    assert "Could not check whether lost leads carried over between halves." in app
    assert "Groups are fixed 20 seconds after the first death; Barons counted in the 60 seconds after that." in app
    assert 'content: "×"' in css and "transform: rotate(-45deg)" in css
    assert ".slip-kind-strip { display: flex; flex-wrap: wrap;" in css
    assert "Games by number of slips" in html
    assert "proof-sample-note" in html and "All p values shown here are one-sided." in html


def test_headcount_panels_keep_their_own_counts_and_small_phone_rate_text():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    assert 'lessonHeadcountScope.textContent = "Barons counted in the 90 seconds after each recorded headcount while ahead by 2,000 or more; counts are not unique matches."' in app
    assert '`${panel.baronTaker} took ${number(item[panel.barons], 0)} Barons this way.`' in app
    assert 'barons: "opponent_barons", baronTaker: "They"' in app
    assert 'barons: "leader_barons", baronTaker: "You"' in app
    mobile = css.split("@media (max-width: 560px)", 1)[1]
    assert ".rate-sentence { font-size: 13px; }" in mobile


def test_slip_text_describes_negative_lead_without_a_negative_number():
    assert _slip_text({
        "lead_before": 2332,
        "lead_after": -837,
        "lost": 3169,
        "deaths": [{}, {}, {}, {}],
        "taken": [{"kind": "elder"}, {"kind": "baron"}],
    }) == "From 2,332 ahead to 837 behind. Lost four players, Elder dragon and Baron. 3,169 gold in 90 seconds."


def test_slip_text_describes_a_single_tower_loss_naturally():
    assert _slip_text({
        "lead_before": 2332,
        "lead_after": 837,
        "lost": 1495,
        "deaths": [],
        "taken": [{"kind": "tower"}],
    }) == "From 2,332 ahead to 837 ahead. Lost a tower. 1,495 gold in 90 seconds."


def test_slip_text_spells_out_player_and_tower_counts_through_nine():
    assert _slip_text({"lost": 0, "deaths": [{}] * 9, "taken": [{"kind": "tower"}] * 2}) == (
        "Lost nine players and two towers. 0 gold in 90 seconds."
    )
    assert _slip_text({"lost": 0, "deaths": [{}] * 10, "taken": [{"kind": "tower"}] * 10}) == (
        "Lost 10 players and 10 towers. 0 gold in 90 seconds."
    )


def test_team_slip_data_preserves_series_event_and_stage(tmp_path):
    games = _sample_games(tmp_path)
    output = tmp_path / "data"
    index = build_data(games, output, minimum_games_led=0, replays=0, invented=True, resamples=PROOF_RESAMPLES)
    slips = [
        slip
        for team in index["teams"]
        for slip in json.loads((output / team["file"]).read_text(encoding="utf-8"))["slips"]
    ]

    assert any(slip["event"] == "LCS" and slip["stage"] == "Playoffs" for slip in slips)


def test_stored_replay_validation_rejects_a_replay_without_any_event():
    match = {
        "player_order": [f"p{index}" for index in range(10)],
        "players": {f"p{index}": {} for index in range(10)},
        "team_order": ["blue", "red"],
        "teams": {"blue": {}, "red": {}},
    }
    frames = [{"t": 720, "p": [[None, None, None] for _ in range(10)], "g": [10000, 10000]}]

    with pytest.raises(ValueError, match="replay.*no events"):
        _validate_replay_frames(frames, match, "for test game")


def test_compact_replay_frames_keep_roster_order_for_players_and_gold():
    game = {
        "players": {"second": {}, "first": {}},
        "teams": {"red": {}, "blue": {}},
    }
    frames = [{
        "t": 720,
        "players": {
            "first": {"x": 1, "y": 2, "alive": True},
            "second": {"x": 3, "y": 4, "alive": False},
        },
        "gold": {"blue": 100, "red": 200},
        "events": [{"kind": "baron", "t": 720}],
    }]

    compact = _compact_frames(frames, game)

    assert compact[0]["p"] == [[3, 4, False], [1, 2, True]]
    assert compact[0]["g"] == [200, 100]


def test_build_does_not_store_a_replay_without_any_event(tmp_path):
    teams = {"blue": {"name": "Blue", "side": "blue"}, "red": {"name": "Red", "side": "red"}}
    players = {
        **{f"b{index}": {"name": f"Blue {index}", "team": "blue"} for index in range(5)},
        **{f"r{index}": {"name": f"Red {index}", "team": "red"} for index in range(5)},
    }
    game = {
        "game_id": "eventless-replay",
        "teams": teams,
        "players": players,
        "winner": "red",
        "length": 900,
        "gold": [[720, 14000, 10000], [810, 11000, 10000]],
        "events": [],
        "pos": [[700, player_id, 1000, 1000, True] for player_id in players],
    }

    index = build_data([game], tmp_path / "data", minimum_games_led=0, replays=1, resamples=PROOF_RESAMPLES)
    team = next(row for row in index["teams"] if row["team"] == "blue")
    data = json.loads((tmp_path / "data" / team["file"]).read_text(encoding="utf-8"))
    assert data["slips"]
    assert all("frames" not in slip for slip in data["slips"])


def test_wide_replay_uses_normal_flow_and_keeps_controls_reachable():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert "listLimit: 10" in app
    assert '"Show more"' in app
    assert "position: sticky" not in css
    assert ".replay-stage { overflow: hidden" not in css
    assert ".slip-list { max-height:" not in css
    assert "overflow-y: auto" not in css
    assert "height: min(440px, calc(100vh - 460px))" in css
    map_end = html.index("</svg>", html.index('id="game-map"'))
    controls = html.index('id="replay-controls"')
    gold_line = html.index('id="lead-chart-wrap"')
    assert map_end < controls < gold_line
    assert 'id="map-player-list"' in html
    assert "overflow-x: clip" in css
    assert "Hold the Lead</p>" not in html
    assert "Watch the moment" not in html
    assert "Lead-loss moments" not in html


def test_film_session_replay_links_print_button_and_shared_favicon_are_present():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'id="practice-print"' in html
    assert 'id="practice-baron-counts"' in html
    assert 'class="practice-episode-groups"' in html
    assert 'id="practice-baron-film"' in html
    assert '$("#practice-print")' in app and "printWithFallback(window, elements.practicePrintNote)" in app
    assert 'state.routeKind === "baron-down"' in app and 'kind: "one-down"' in app
    assert "link.href = addressFor(\"slips\"" in app
    assert '"A second one dies"' in app
    assert '"You trade one back"' in app
    assert '"Nobody else dies"' in app
    assert '"No replay in demo"' in app
    assert '"practice-film-dates"' in app
    assert '"for 20 seconds nobody else dies. Trade one back or leave."' in app
    assert '"a point if no second player dies, two if you also trade one back."' in app
    assert "proofLedLossAnswer(sensitivity.led_loss)" in app
    assert "proofCorrelationAnswer(sensitivity.rate, splitCount, \"slip rates\")" in app
    assert "it is not a confidence interval" in app
    assert 'id="proof-rate-histogram"' in html and 'id="proof-fairness-histogram"' in html
    assert "document.title = `${state.team.name} ${browserPageNames[state.page]} - Hold the Lead`" in app
    assert '"No replay in demo"' in app
    assert 'node("div", "opponent-slip-link opponent-no-replay")' in app
    assert "data:image/svg+xml," in html
    assert ".practice-print-button { display: none !important; }" in css


def test_replay_controls_support_smooth_speeds_and_single_native_space_toggle():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")

    assert 'data-speed="1"' in html and 'data-speed="4"' in html and 'data-speed="8"' in html
    assert "speed: 4" in app and "state.currentTime += (now - state.lastTick) / 1000 * state.speed" in app
    assert 'if (event.target === elements.play) return;' in app
    assert 'event.target.closest?.("#replay-controls")' in app
    assert "interpolateReplayFrame(frames, state.currentTime)" in app
    assert "No replay for this one in the demo. What happened:" in app
    assert 'node("span", "replay-badge", "Has replay")' in app
    assert 'height: 70px;' in css


def test_slips_filter_and_responsive_layout_match_the_compact_replay_design():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'id="kind-filter"' not in html
    assert 'id="has-replay-filter"' in html and 'id="lost-filter"' in html
    assert "height: min(440px, calc(100vh - 460px))" in css
    assert "white-space: nowrap" in css
    assert "#lead-start-value" in css or 'x="30" y="12"' in html
    assert "state.team.episode_summary?.by_group" in app
    assert 'id="slip-kind-context"' in html and "In all leagues, teams lost" in app
    assert ".lead-slip-cell small" in css and "font-size: 13px;" in css
    assert "max-width: none" in css
    assert 'id="proof-held-up-detail"' in html and 'id="proof-kinds"' in html
    assert ".proof-kind-table" in css and ".proof-summary" in css
    assert ".baron-headcount-number.they-take" in css and ".baron-headcount-number.you-take" in css
    assert 'content: "×"' in css and ".baron-player-mark.theirs.is-dead::after { transform: rotate(-45deg); }" in css
    assert "padding: 40px 28px 64px" in css


def test_core_javascript_node_tests():
    subprocess.run(
        ["node", "--test", "tests/core.test.mjs"],
        cwd=ROOT,
        check=True,
    )


def test_web_app_javascript_syntax():
    subprocess.run(
        ["node", "--check", "web/app.js"],
        cwd=ROOT,
        check=True,
    )


def test_web_shell_has_loading_error_and_accessible_replay_states():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    assert 'id="loading-status"' in html and 'role="status"' in html
    assert 'id="load-error"' in html and 'role="alert"' in html
    assert 'aria-busy="true"' in html and 'setAttribute("aria-busy", String(loading))' in app
    assert 'querySelectorAll(".page-view").forEach((page) => { page.hidden = true; })' in app
    assert 'aria-describedby="map-player-summary"' in html and 'id="map-player-summary"' in html
    assert "describeMapPlayers(frame" in app
    assert "loadIndex().catch(showLoadError)" in app


def test_target_mobile_breakpoints_stack_overview_and_navigation():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert "grid-template-columns: repeat(2, minmax(0, 1fr));" in css
    tablet = css.split("@media (max-width: 900px) {", 1)[1].split("\n}", 1)[0]
    mobile = css.split("@media (max-width: 560px) {", 1)[1].split("\n}", 1)[0]
    assert ".lesson-baron-picture { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr));" in css
    assert "min-width: 880px" not in css and "overflow-x: clip" in css
    assert ".slip-kind-strip { display: flex; flex-wrap: wrap;" in css
    assert ".baron-headcount-panel { display: flex; flex-direction: column;" in css
    assert "min-height: 220px" not in css and "max-height: 300px" not in css
    assert ".baron-headcount-number {" in css and "font-size: clamp(34px, 4vw, 52px);" in css
    assert "font-size: 40px;" in css
    assert "overflow-wrap: anywhere" in css
    assert ".slip-kind-strip { display: grid;" not in css
    assert 'id="slip-kind-strip"' in html
    assert 'id="lesson-episode-table"' in html
    assert ".site-header { min-height: 64px; flex-wrap: wrap;" in mobile
    assert ".site-header nav { flex: 1 0 100%; justify-content: space-between;" in mobile
    assert 'id="lessons-nav" href="#lessons" aria-current="page">Lessons' in html
    assert 'id="opponent-slips"' in html
    assert 'id="lesson-slip-table"' in html
    assert 'id="lesson-baron-picture"' in html
    assert "Match data provided by GRID, © GRID eSports GmbH and Riot Games, Inc.; not endorsed by Riot Games, Cloud9, JetBrains or GRID." in html
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    core = (ROOT / "web" / "core.js").read_text(encoding="utf-8")
    assert "second deaths cost Baron. Watch" in core
    assert "Small sample." in app
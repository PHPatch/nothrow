import ast
import json
import re
import subprocess
import time
from pathlib import Path

import pytest

import nothrow.build as build_module
from nothrow.build import TEAM_FILE_LIMIT, _baron_film, _baron_headcounts, _compact_frames, _episode_film, _lead_slip_cells, _league_codes, _period_summary, _read_games, _slip_text, _validate_replay_frames, build_data
from nothrow.feed import read_series
from nothrow.sample import write_sample
from nothrow.slips import lead_at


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


def _project_stats_from_sources():
    docs = ROOT / "docs" / "junie"
    steps = sum(bool(re.fullmatch(r"p\d+\.txt", path.name)) for path in docs.iterdir())
    python_tests = sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
        for path in (ROOT / "tests").glob("test_*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    )
    node_tests = sum(
        len(re.findall(r"(?m)^\s*test\s*\(", path.read_text(encoding="utf-8")))
        for path in (ROOT / "tests").glob("*.mjs")
    )
    return {"steps": steps, "tests": python_tests + node_tests}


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
    assert index["project_stats"] == _project_stats_from_sources()
    assert set(index["league"]) == {"games_led", "led_lost", "rate", "kind_outcomes"}
    assert index["proof"]["shuffles"] == PROOF_RESAMPLES
    assert index["proof"]["random_splits"] == PROOF_RESAMPLES
    assert index["proof"]["slip_rate_power"]["simulations"] == PROOF_RESAMPLES
    assert index["lessons"]["episodes"]["summary"]["episodes"] > 0
    assert index["minimum_games_led"] == 5
    assert sum(team["episode_summary"]["episodes"] for team in index["teams"]) <= index["lessons"]["episodes"]["summary"]["episodes"]
    assert index["lessons"]["episodes"]["adjusted"]["resamples"] == PROOF_RESAMPLES
    assert (output / "index.json").stat().st_size < 200_000
    assert len(index["lessons"]["episodes"]["comparison_marginals"]) == 6
    assert [item["band"] for item in index["lessons"]["episodes"]["comparison_marginals"][:3]] == [
        "before 25", "25 to 30", "30 on",
    ]
    assert [item["band"] for item in index["lessons"]["episodes"]["comparison_marginals"][3:]] == [
        "2,000-3,999", "4,000-6,999", "7,000 on",
    ]
    for group in ("second", "traded", "alone"):
        assert {"episodes", "opponent_takes", "leader_takes", "games_won"} <= index["lessons"]["episodes"]["by_group"][group].keys()
    assert "caught_adjustment" not in index["proof"]
    assert len(index["proof"]["kinds"]) == 5
    for headcount in ("5v5", "4v5", "5v4"):
        assert index["lessons"]["baron"]["headcounts"][headcount]["moments"] >= 10
        assert index["lessons"]["baron"]["headcounts"][headcount]["games"] >= 10
    assert index["lessons"]["baron"]["headcounts"]["4v5"]["opponent_takes"] >= 10
    assert "opponent_barons" in index["lessons"]["baron"]["headcounts"]["4v5"]
    assert index["lessons"]["baron"]["headcounts"]["5v4"]["leader_takes"] >= 10
    assert index["teams"]
    assert all(team["games_led"] >= 5 for team in index["teams"])
    assert all(set(team) == {"team", "name", "games_led", "led_lost", "slips", "rate", "kinds", "episode_summary", "file"} for team in index["teams"])
    assert all(
        set(counts) == {"episodes", "opponent_takes", "leader_takes"}
        for team in index["teams"]
        for counts in team["episode_summary"]["by_group"].values()
    )
    assert not _contains_key(index, "league_without_team")
    assert [team["name"] for team in index["teams"]] == sorted(team["name"] for team in index["teams"])

    northgate = next(team for team in index["teams"] if team["name"] == "Northgate")
    assert northgate["games_led"] >= 5
    northgate_data = json.loads((output / northgate["file"]).read_text(encoding="utf-8"))
    assert len(northgate_data["slips"]) == northgate["slips"]

    episode_replays = 0
    for team in index["teams"]:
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
            assert {"opponent_id", "opponent", "date", "event", "game", "side", "start", "lead_before", "lead_after",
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


def test_slip_replay_selection_favors_the_most_common_kind_before_largest_losses():
    slips = [
        {"kind": "objective", "lost": 9000, "game_id": "objective-one", "start": 1},
        {"kind": "objective", "lost": 8000, "game_id": "objective-two", "start": 2},
        {"kind": "fight", "lost": 4000, "game_id": "fight-one", "start": 3},
        {"kind": "fight", "lost": 3000, "game_id": "fight-two", "start": 4},
        {"kind": "fight", "lost": 2000, "game_id": "fight-three", "start": 5},
        {"kind": "fight", "lost": 1000, "game_id": "fight-four", "start": 6},
    ]

    selected = build_module._prioritize_slip_replays(slips, 3)

    assert [slip["kind"] for slip in selected] == ["fight", "fight", "fight"]
    assert [slip["game_id"] for slip in selected] == ["fight-one", "fight-two", "fight-three"]


def test_sample_publishes_all_page_data_and_has_no_empty_case_tables(tmp_path):
    games = _sample_games(tmp_path)
    output = tmp_path / "web" / "sample"
    index = build_data(games, output, minimum_games_led=5, invented=True, resamples=PROOF_RESAMPLES)
    assert {"teams", "league", "lessons", "proof", "seasons"} <= index.keys()
    lessons = index["lessons"]
    baron = lessons["baron"]
    episodes = lessons["episodes"]

    assert {"headcounts", "adjusted", "by_season"} <= baron.keys()
    assert {"summary", "by_group", "comparison_marginals", "adjusted", "by_season"} <= episodes.keys()
    assert len(episodes["comparison_cells"]) == 9
    assert {"eligible_teams", "minimum_led_games", "minimum_half_led_games", "split_sensitivity", "slip_rate_power",
            "rate", "led_loss", "fairness", "kinds", "practical", "slip_buckets"} <= index["proof"].keys()
    assert episodes["summary"]["episodes"] > 0
    assert episodes["by_group"]["second"]["episodes"] > 0
    assert episodes["by_group"]["alone"]["episodes"] + episodes["by_group"]["traded"]["episodes"] > 0
    assert any(item["second"]["episodes"] + item["no_second"]["episodes"] for item in episodes["comparison_marginals"])
    assert lessons["lead_slips"] and any(item["observations"] for item in lessons["lead_slips"])
    assert index["proof"]["kinds"] and index["proof"]["slip_buckets"]
    assert all(item["moments"] for item in baron["headcounts"].values())

    team = next(item for item in index["teams"] if item["slips"] and item["episode_summary"]["episodes"])
    detail = json.loads((output / team["file"]).read_text(encoding="utf-8"))
    assert detail["slips"]
    assert detail["episodes"]
    assert any(other["team"] != team["team"] for other in index["teams"])

    page_copy = "\n".join((ROOT / "web" / name).read_text(encoding="utf-8") for name in ("app.js", "core.js"))
    assert "We could not show that how often a team slips carries over to later matches." in page_copy
    assert "The same drill for every team: we could not show that a team's kinds of slip carry over to later matches." in page_copy
    assert (output / "index.json").stat().st_size < 260_000


def test_episode_replay_selection_keeps_traded_baron_answer_ahead_of_older_alone_case(monkeypatch):
    episodes = [
        {"game_id": "alone", "team": "picked", "date": "2026-01-01", "number": 1, "t": 100,
         "group": "alone", "outcome": "opponent", "taken_at": 150},
        {"game_id": "second-old", "team": "picked", "date": "2026-01-02", "number": 1, "t": 100,
         "group": "second", "outcome": "opponent", "taken_at": 150},
        {"game_id": "second-new", "team": "picked", "date": "2026-01-04", "number": 1, "t": 100,
         "group": "second", "outcome": "opponent", "taken_at": 150},
        {"game_id": "second-middle", "team": "picked", "date": "2026-01-03", "number": 1, "t": 100,
         "group": "second", "outcome": "opponent", "taken_at": 150},
        {"game_id": "traded-answer", "team": "picked", "date": "2026-01-05", "number": 3, "t": 100,
         "group": "traded", "outcome": "leader", "taken_at": 150},
    ]
    games = [{"game_id": episode["game_id"]} for episode in episodes]
    monkeypatch.setattr(build_module, "replay_window", lambda game, start, end, interval=6: [{"t": start}])

    film = _episode_film(games, episodes, "picked")

    assert [episode["game_id"] for episode in film if "_frames" in episode] == [
        "second-new", "second-middle", "second-old", "traded-answer",
    ]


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

    periods = _period_summary([game], "blue")

    assert periods == [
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
    assert 'name: "Baron, one down"' in app
    assert 'context: "These cases are counted separately from the slips."' in app
    assert "In all leagues, teams lost" in app
    assert '`${teamName}: they took Baron after ${formatNumber(takes)} of ${formatNumber(episodes)} second deaths. Watch`' in core
    assert 'proofHeadlineLines(state.index).join("\\n")' in app
    assert 'elements.proofAdjustmentTitle.textContent = "How the adjusted comparison is worked out"' in app
    assert '<h3 id="proof-adjustment-title">How the adjusted comparison is worked out</h3>' in html
    assert 'decision === "Yes" ? "Held up" : decision === "Not shown" ? "Not shown" : decision' in app
    assert "Not shown: how often teams let leads slip" in core
    assert "We could not show that how often a team slips carries over to later matches." in core
    assert "The picture shows the simplest case. In ${number(item.opponent_lost_too, 0)} of the ${number(episodes, 0)} the opponent had lost someone too." in app
    assert "Groups are fixed 20 seconds after the first death; Barons counted in the 60 seconds after that." in app
    assert 'content: "×"' in css and "transform: rotate(-45deg)" in css
    assert ".slip-kind-strip { display: flex; flex-wrap: wrap;" in css
    assert "Games by number of slips" in html
    assert "proof-sample-note" in html and "All p values shown here are one-sided." in html


def test_headcount_panels_keep_their_own_counts_and_small_phone_rate_text():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    assert 'lessonHeadcountScope.textContent = "Barons counted in the 90 seconds after each recorded headcount while ahead by 2,000 or more; counts are not unique matches."' in app
    assert "different Barons: one Baron can be counted at more than one moment." in app
    assert 'barons: "opponent_barons"' in app
    assert 'barons: "leader_barons"' in app
    mobile = css.split("@media (max-width: 560px)", 1)[1]
    assert ".rate-sentence { font-size: 13px; }" in mobile


def test_film_and_replay_pages_keep_the_requested_counts_loading_and_labels():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")

    loading = app.index('elements.opponentSlips.append(node("p", "opponent-loading", `Loading ${opponent.name}\'s film...`))')
    fetch = app.index("const detail = await getJson(`${state.source}/${file}`)", loading)
    assert loading < fetch
    assert "What happened most in your slips: ${mostCommonLabel}, ${number(mostCommonCount, 0)} of ${number(state.team.slips, 0)}." in app
    assert "practiceSlipReplays(state.detail.slips || [], mostCommonKind)" in app
    assert "practiceSlipReplayNote(replaySlips.length)" in app
    assert "The same drill for every team: we could not show that a team's kinds of slip carry over to later matches." in app
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert html.index('id="practice-slips"') < html.index('id="practice-baron-title"') < html.index('id="practice-drill"')
    assert ".practice-example-link { display: grid; gap: 4px; padding: 10px 12px;" in css
    assert "#practice-slips .practice-example-link" in css and "@page { size: Letter;" in css
    assert "lesson-episode-note" not in html
    assert ".practice-episode-counts.team-outcome" in css and ".practice-episode-counts.all-teams-outcome" in css
    assert "player-list-yours" in app and "player-list-theirs" in app
    assert ".player-list-initials.player-list-yours { color: #286c57; }" in css
    assert ".player-list-initials.player-list-theirs { color: #a04937; }" in css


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
    assert "document.title = `${state.team.name} ${browserPageNames[state.page]} - NoThrow`" in app
    assert '"No replay in demo"' in app
    assert 'node("div", "opponent-slip-link opponent-no-replay")' in app
    assert "data:image/svg+xml," in html
    assert ".practice-print-button { display: none !important; }" in css


def test_nothrow_branding_is_used_on_lessons_browser_titles_and_print():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert "<title>NoThrow</title>" in html
    assert 'aria-label="NoThrow home">NoThrow</a>' in html
    assert '<small id="brand-tagline" hidden>For League of Legends coaches: see how leads are lost, and what to practice.</small>' in html
    assert "practise" not in html.casefold()
    assert "document.title = `${state.team.name} ${browserPageNames[state.page]} - NoThrow`" in app
    assert 'elements.brandTagline.hidden = state.page !== "lessons"' in app
    assert '" NoThrow invented sample data."' in app
    assert 'Invented NoThrow sample data' in html
    assert '<h1 id="practice-print-title" class="visually-hidden practice-print-title">NoThrow — Film session</h1>' in html


def test_legacy_product_and_package_names_are_absent_outside_junie_history():
    legacy_brand = " ".join(("Hold", "the", "Lead")).casefold()
    legacy_package = "".join(("hold", "lead"))

    for path in ROOT.rglob("*"):
        relative = path.relative_to(ROOT)
        if (
            not path.is_file()
            or any(part in {".git", ".pytest_cache", "__pycache__"} for part in relative.parts)
            or relative.parts[:2] == ("docs", "junie")
        ):
            continue
        assert legacy_brand not in str(relative).casefold()
        assert legacy_package not in str(relative).casefold()
        content = path.read_text(encoding="utf-8", errors="ignore").casefold()
        assert legacy_brand not in content
        assert legacy_package not in content


def test_film_and_opponent_copy_replay_layout_and_print_rules_match_the_review():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert html.count("One down, Baron up") == 1
    assert 'id="headcount-title">At any moment: count heads' in html
    assert "One down with Baron up? Don't lose another." in app
    assert 'for (const key of ["second", "alone", "traded"])' in app
    assert "episodeOutcomeLines(own, all)" in app
    assert 'episodeOpponentSentence({' in app and 'publicTeamName(episode.team, episode.team_name, opponent.name)' in app
    assert "episode.team_name ||" not in app and "episode.opponent_name || episode.opponent" not in app
    assert 'for (const cellData of episodes.comparison_marginals || [])' in app
    assert "a second death goes with losing Baron" in app
    assert 'grid-template-areas: "slider slider" "start end"' in css
    assert 'elements.slider.parentElement.style.setProperty("--marker-space"' in app
    assert ".check-filter { display: inline-flex; min-height: 44px;" in css
    assert ".check-filter input { width: 20px; height: 20px;" in css
    assert ".map-base-studied { fill: #286c57; }" in css and ".map-base-opponent { fill: #a04937; }" in css
    assert "@page { size: Letter;" in css
    assert '.practice-sheet > section[aria-labelledby="practice-baron-film-title"]' not in css
    assert ".practice-episode-groups { grid-template-columns: repeat(3" in css


def test_lessons_episode_panels_and_next_opponent_cases_match_the_review():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")

    assert ".lesson-episode-picture .baron-headcount-number { margin: 0; font-size: clamp(42px" in css
    assert ".lesson-baron-picture .baron-headcount-number { font-size: clamp(24px" in css
    assert 'episodeTakeLine(item, "leader", "You take it:")' in app
    assert 'node("h3", "opponent-slip-heading", "One down, Baron up")' in app
    assert "${episode.date || \"Date not recorded\"} · Game ${gameNumber} vs ${matchOpponent}" in app
    assert "sliderMark.style.left = `${marker.labelCenter}px`" in app
    assert "episodeDetails," in app


def test_replay_labels_and_card_layout_stay_consistent_with_the_picked_team():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    episode_render = app.split("function renderEpisodePicture(groups) {", 1)[1].split("\nfunction renderLessons()", 1)[0]

    assert 'id="picked-team-label"' in html and 'id="opponent-team-label"' in html
    assert 'id="blue-team-label"' not in html and 'id="red-team-label"' not in html
    assert 'pickedTeamLabel: $("#picked-team-label")' in app
    assert 'opponentTeamLabel: $("#opponent-team-label")' in app
    assert "return replayTeamPerspective(pickedId, teams, {" in app
    assert "perspective.roleFor(String(player.team))" in app
    assert "perspective.bases.blue" in app and "perspective.bases.red" in app
    assert "elements.pickedTeamLabel.textContent = perspective.picked.legend" in app
    assert "elements.opponentTeamLabel.textContent = perspective.opponent.legend" in app

    assert "heading.append(title, rate)" in episode_render
    assert "card.append(marks, heading, meaning, detail, complement)" in episode_render
    assert episode_render.index("card.append(marks, heading, meaning, detail, complement)") < episode_render.index(
        'card.append(node("small", "episode-picture-note"',
    )
    assert ".lesson-episode-picture .baron-headcount-heading { display: flex;" in css
    assert "flex-direction: column; align-items: flex-start; gap: 10px;" in css


def test_one_down_slips_heading_uses_cases():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'slipListTitle: $("#slips-title")' in app
    assert "elements.slipListTitle.textContent = slipListTitle(state.kindFilter)" in app
    assert 'id="slips-title">Slip list</h2>' in html


def test_lessons_watch_opens_first_prioritized_case_and_uses_plain_observation_copy():
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'id="lesson-subtitle" class="lesson-subtitle">You are ahead, Baron is up and your first player dies. Look at the next 20 seconds.</p>' in html
    assert "const firstEpisode = orderedEpisodeCases(state.detail?.episodes || []).find" in app
    assert "gameId: firstEpisode?.game_id" in app
    assert "start: firstEpisode?.start" in app
    assert "orderedEpisodeCases(filtered)" in app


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
    assert 'height: 84px;' in css


def test_slips_filter_and_responsive_layout_match_the_compact_replay_design():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'id="kind-filter"' not in html
    assert 'id="has-replay-filter"' in html and 'id="lost-filter"' in html
    assert "height: min(440px, calc(100vh - 460px))" in css
    assert "white-space: nowrap" in css
    assert 'viewBox="0 -14 640 84"' in html and 'x="20" y="-2"' in html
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
    assert ".lesson-baron-picture .baron-headcount-number { margin: 4px 0 2px; line-height: 1.1; }" in mobile
    assert "min-height: 220px" not in css and "max-height: 300px" not in css
    assert ".baron-headcount-number {" in css and "font-size: clamp(34px, 4vw, 52px);" in css
    assert "font-size: 40px;" in css
    assert "overflow-wrap: anywhere" in css
    assert ".slip-kind-strip { display: grid;" not in css
    assert 'id="slip-kind-strip"' in html
    assert 'id="lesson-episode-table"' in html
    assert ".site-header { min-height: 64px; flex-wrap: wrap;" in mobile
    assert ".site-header nav { flex: 1 1 100%; width: 100%; justify-content: flex-start;" in mobile
    assert "overflow-x: auto" in css and "white-space: nowrap" in css
    assert 'id="lessons-nav" href="#lessons" aria-current="page">Lessons' in html
    assert 'id="opponent-slips"' in html
    assert 'id="lesson-slip-table"' in html
    assert 'id="lesson-baron-picture"' in html
    assert "NoThrow isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc. Match data provided by GRID. Not affiliated with Cloud9, JetBrains or GRID." in html
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    core = (ROOT / "web" / "core.js").read_text(encoding="utf-8")
    assert "they took Baron after" in core
    assert "Small sample." in app


def test_build_history_page_has_repo_counts_scrollable_navigation_and_film_only_print():
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    mobile = css.split("@media (max-width: 560px) {", 1)[1].split("\n}", 1)[0]
    printed = css.split("@media print {", 1)[1].split("\n}", 1)[0]

    assert '<a id="built-nav" href="#built">How it was built</a>' in html
    assert html.count('id="lessons-nav"') + html.count('id="slips-nav"') + html.count('id="practice-nav"') + html.count('id="opponent-nav"') + html.count('id="proof-nav"') + html.count('id="built-nav"') == 6
    assert "JetBrains Junie wrote the code of NoThrow, step by step, from written tasks. From step 7 on, the result was checked outside Junie on the real matches, and the faults went back as the next task." in html
    assert "Step 25 brought the Proof data back and added a page check that would have caught it." in html
    assert "What Junie never saw" in html and "Junie never saw the real match feeds." in html
    assert "23 of 57 takes" in html and "first 20 seconds, before Baron outcomes" in html
    assert all(f'data-label="{label}"' in html for label in ("What was asked", "What the check found", "What changed"))
    assert "@media (max-width: 700px)" in css and ".built-history-wrap { overflow-x: visible; }" in css
    assert html.count("<li><strong>") == 5
    assert "projectStats.steps" in app and "projectStats.tests" in app
    assert "nav.scrollLeft" in app
    assert "overflow-x: auto" in css and ".site-header nav { flex: 1 1 100%; width: 100%; justify-content: flex-start;" in mobile
    assert "#built-page { display: none !important; }" in printed
    assert "#practice-page { display: block !important;" in printed
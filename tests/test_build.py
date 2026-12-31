import json
import subprocess
from pathlib import Path

from holdlead.build import TEAM_FILE_LIMIT, _slip_text, build_data
from holdlead.feed import read_series
from holdlead.sample import write_sample
from holdlead.slips import lead_at
from holdlead.slips import team_table


ROOT = Path(__file__).resolve().parents[1]


def _sample_games(directory):
    feeds = directory / "feeds"
    write_sample(feeds)
    return [game for path in sorted(feeds.glob("*.jsonl")) for game in read_series(path)]


def test_build_sample_index_and_replay_files(tmp_path):
    games = _sample_games(tmp_path)
    output = tmp_path / "web" / "sample"

    index = build_data(games, output, minimum_games_led=5, replays=2, invented=True)

    assert index["invented"] is True
    assert index["league"]["team"] == "league"
    assert index["proof"]["shuffles"] == 10_000
    assert len(index["proof"]["kinds"]) == 5
    assert index["teams"]
    expected_rows = {row["team"]: row for row in team_table(games)}
    assert all(team["games_led"] >= 5 for team in index["teams"])
    assert [team["rank"] for team in index["teams"]] == list(range(1, len(index["teams"]) + 1))
    assert [team["rate"] for team in index["teams"]] == sorted(team["rate"] for team in index["teams"])

    northgate = next(team for team in index["teams"] if team["name"] == "Northgate")
    assert (northgate["games_led"], northgate["slips"], northgate["rate"]) == (10, 8, 1.0)
    northgate_data = json.loads((output / northgate["file"]).read_text(encoding="utf-8"))
    assert len(northgate_data["slips"]) == 8

    for team in index["teams"]:
        assert team["last_game"] == max(
            game["date"] for game in games if team["team"] in game["teams"]
        )
        assert team["games"] == expected_rows[team["team"]]["games"]
        path = output / team["file"]
        assert path.stat().st_size <= TEAM_FILE_LIMIT
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["slips"] == sorted(
            data["slips"], key=lambda slip: (slip["date"] or "", slip["game"] or 0, slip["start"]), reverse=True
        )
        replay_slips = [slip for slip in data["slips"] if "frames" in slip]
        assert len(replay_slips) <= 2
        assert len({slip["game_id"] for slip in replay_slips}) == len(replay_slips)
        for slip in data["slips"]:
            assert {"opponent", "date", "event", "game", "side", "start", "lead_before", "lead_after",
                    "lost", "kind", "deaths", "taken", "won", "text"} <= slip.keys()
            assert slip["text"].endswith(".")
            if "frames" in slip:
                assert slip["frames"]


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

    index = build_data(games, tmp_path / "data", minimum_games_led=2, replays=0)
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

    index = build_data([game], tmp_path / "data", minimum_games_led=0, replays=0)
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


def test_team_slip_data_preserves_series_event_and_stage(tmp_path):
    games = _sample_games(tmp_path)
    output = tmp_path / "data"
    index = build_data(games, output, minimum_games_led=0, replays=0, invented=True)
    slips = [
        slip
        for team in index["teams"]
        for slip in json.loads((output / team["file"]).read_text(encoding="utf-8"))["slips"]
    ]

    assert any(slip["event"] == "LCS" and slip["stage"] == "Playoffs" for slip in slips)


def test_wide_replay_stays_sticky_and_slip_list_is_bounded_and_mobile_safe():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert "listLimit: 10" in app
    assert '"Show more"' in app
    assert "position: sticky" in css
    assert "overflow-x: clip" in css
    assert "Hold the Lead</p>" not in html
    assert "Watch the moment" not in html
    assert "Lead-loss moments" not in html


def test_core_javascript_node_tests():
    subprocess.run(
        ["node", "--test", "tests/core.test.mjs"],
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

    assert "grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);" in css
    tablet = css.split("@media (max-width: 900px) {", 1)[1].split("\n}", 1)[0]
    mobile = css.split("@media (max-width: 560px) {", 1)[1].split("\n}", 1)[0]
    assert ".overview-grid { grid-template-columns: minmax(0, 1fr); }" in tablet
    assert ".site-header { min-height: 64px; flex-wrap: wrap;" in mobile
    assert ".site-header nav { flex: 1 0 100%; justify-content: space-between;" in mobile
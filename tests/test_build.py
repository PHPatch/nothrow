import json
import subprocess
import time
from pathlib import Path

from holdlead.build import TEAM_FILE_LIMIT, _lesson_headline, _slip_text, _slip_time_outcomes, build_data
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
    assert index["proof"]["random_splits"] == 1_000
    assert index["proof"]["slip_rate_power"]["simulations"] == 2_000
    assert index["proof"]["caught_adjustment"]["resamples"] == 1_000
    assert len(index["proof"]["kinds"]) == 5
    assert [band["band"] for band in index["lessons"]["time_bands"]] == [
        "Before 25:00", "25:00–29:59", "30:00 and later",
    ]
    assert index["teams"]
    expected_rows = {row["team"]: row for row in team_table(games)}
    assert all(team["games_led"] >= 5 for team in index["teams"])
    assert [team["name"] for team in index["teams"]] == sorted(team["name"] for team in index["teams"])

    northgate = next(team for team in index["teams"] if team["name"] == "Northgate")
    assert northgate["games_led"] >= 5
    northgate_data = json.loads((output / northgate["file"]).read_text(encoding="utf-8"))
    assert len(northgate_data["slips"]) == northgate["slips"]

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


def test_lesson_headline_uses_significant_two_proportion_comparison():
    outcomes = {
        "fight": {"slips": 250, "games": 200, "games_lost": 80, "loss_share": 0.4},
        "caught-objective": {"slips": 300, "games": 100, "games_lost": 45, "loss_share": 0.45},
        "caught": {"slips": 250, "games": 100, "games_lost": 28, "loss_share": 0.28},
        "objective": {"slips": 250, "games": 100, "games_lost": 38, "loss_share": 0.38},
        "map": {"slips": 210, "games": 100, "games_lost": 12, "loss_share": 0.12},
    }

    headline = _lesson_headline(outcomes)

    assert headline["special"] is True
    assert headline["p"] < 0.05
    assert "Caught just before an objective: teams went on to lose 45% of those games (45 of 100)" in headline["text"]
    assert "caught somewhere else, 28% (28 of 100)" in headline["text"]


def test_lesson_headline_falls_back_to_highest_share_when_difference_is_not_significant():
    outcomes = {
        "fight": {"slips": 10, "games": 10, "games_lost": 2, "loss_share": 0.2},
        "caught-objective": {"slips": 10, "games": 10, "games_lost": 3, "loss_share": 0.3},
        "caught": {"slips": 10, "games": 10, "games_lost": 4, "loss_share": 0.4},
        "objective": {"slips": 10, "games": 10, "games_lost": 1, "loss_share": 0.1},
        "map": {"slips": 10, "games": 10, "games_lost": 0, "loss_share": 0},
    }

    headline = _lesson_headline(outcomes)

    assert headline["special"] is False
    assert headline["kind"] == "caught"
    assert "Caught somewhere else" in headline["text"]
    assert headline["p"] >= 0.05


def test_lesson_time_bands_count_each_team_game_once_per_kind(monkeypatch):
    games = [
        {"game_id": "early", "teams": {"blue": {}, "red": {}}, "winner": "red"},
        {"game_id": "middle", "teams": {"blue": {}, "red": {}}, "winner": "blue"},
        {"game_id": "late", "teams": {"blue": {}, "red": {}}, "winner": "red"},
    ]
    found = {
        ("early", "blue"): [
            {"kind": "caught-objective", "start": 1490},
            {"kind": "caught-objective", "start": 1495},
        ],
        ("middle", "blue"): [{"kind": "caught", "start": 1500}],
        ("late", "blue"): [{"kind": "caught", "start": 1800}],
    }
    monkeypatch.setattr(
        "holdlead.build.find_slips",
        lambda game, team: found.get((game["game_id"], team), []),
    )

    outcomes = _slip_time_outcomes(games)

    assert outcomes == [
        {
            "band": "Before 25:00",
            "caught-objective": {"games": 1, "games_lost": 1, "loss_share": 1.0},
            "caught": {"games": 0, "games_lost": 0, "loss_share": 0},
        },
        {
            "band": "25:00–29:59",
            "caught-objective": {"games": 0, "games_lost": 0, "loss_share": 0},
            "caught": {"games": 1, "games_lost": 0, "loss_share": 0.0},
        },
        {
            "band": "30:00 and later",
            "caught-objective": {"games": 0, "games_lost": 0, "loss_share": 0},
            "caught": {"games": 1, "games_lost": 1, "loss_share": 1.0},
        },
    ]


def test_sample_has_eight_teams_sixty_series_and_stays_under_one_megabyte(tmp_path):
    started = time.monotonic()
    games = _sample_games(tmp_path)
    index = build_data(games, tmp_path / "web" / "sample", minimum_games_led=5, invented=True)
    elapsed = time.monotonic() - started

    assert elapsed < 10
    assert len(games) == 120
    assert len(index["teams"]) == 8
    assert index["proof"]["eligible_teams"] == 8
    assert len(list((tmp_path / "feeds").glob("events_*.jsonl"))) == 60
    assert sum(path.stat().st_size for path in (tmp_path / "web" / "sample").iterdir()) < 1_000_000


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
    index = build_data(games, output, minimum_games_led=0, replays=0, invented=True)
    slips = [
        slip
        for team in index["teams"]
        for slip in json.loads((output / team["file"]).read_text(encoding="utf-8"))["slips"]
    ]

    assert any(slip["event"] == "LCS" and slip["stage"] == "Playoffs" for slip in slips)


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
    assert "height: min(460px, calc(100vh - 460px))" in css
    map_end = html.index("</svg>", html.index('id="game-map"'))
    controls = html.index('id="replay-controls"')
    gold_line = html.index('id="lead-chart-wrap"')
    assert map_end < controls < gold_line
    assert 'id="map-player-list"' in html
    assert "overflow-x: clip" in css
    assert "Hold the Lead</p>" not in html
    assert "Watch the moment" not in html
    assert "Lead-loss moments" not in html


def test_practice_replay_links_print_button_and_shared_favicon_are_present():
    css = (ROOT / "web" / "style.css").read_text(encoding="utf-8")
    app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")

    assert 'id="practice-print"' in html
    assert 'id="practice-league-summary"' in html
    assert '$("#practice-print")' in app and "window.print()" in app
    assert "practiceLeagueSentence(recommendation.kind" in app
    assert "replayLink.href = addressFor(\"slips\"" in app
    assert 'Can we tell which teams will let leads slip? Not from this data.' in app
    assert "ways of splitting each team's matches" in app
    assert "it is not a confidence interval" in app
    assert 'id="proof-rate-histogram"' in html and 'id="proof-fairness-histogram"' in html
    assert "document.title = `${state.team.name} ${browserPageNames[state.page]} - Hold the Lead`" in app
    assert 'node("span", "opponent-watch-action", "Watch replay")' in app
    assert "data:image/svg+xml," in html
    assert ".practice-print-button { display: none !important; }" in css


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
    assert ".lesson-card { grid-template-columns: minmax(140px, 0.8fr)" in tablet
    assert ".lesson-card { grid-template-columns: minmax(0, 1fr);" in mobile
    assert ".site-header { min-height: 64px; flex-wrap: wrap;" in mobile
    assert ".site-header nav { flex: 1 0 100%; justify-content: space-between;" in mobile
    assert 'id="lessons-nav" href="#lessons" aria-current="page">Lessons' in html
    assert 'id="opponent-slips"' in html
    assert 'id="lesson-time-bands"' in html
    assert "Match data provided by GRID, © GRID eSports GmbH and Riot Games, Inc.; not endorsed by Riot Games, Cloud9, JetBrains or GRID." in html
    assert "See ${state.team.name}'s" in (ROOT / "web" / "app.js").read_text(encoding="utf-8")
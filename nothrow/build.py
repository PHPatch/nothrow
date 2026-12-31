import argparse
import ast
import json
import re
import tempfile
from pathlib import Path
from urllib.parse import quote

from .baron import analyze_baron
from .episodes import analyze_episodes
from .feed import normalize_game, read_series
from .proof import analyze_proof
from .sample import write_sample
from .slips import LEAD_THRESHOLD, SLIP_DROP, SLIP_KINDS, SLIP_WINDOW, find_slips, lead_at, replay, replay_window, team_table


ROOT = Path(__file__).resolve().parents[1]
TEAM_FILE_LIMIT = 400_000
SAMPLE_MINIMUM_GAMES = 5
LEAD_PERIODS = ((720, 1200, "12-20"), (1200, 1500, "20-25"), (1500, 1800, "25-30"), (1800, None, "30+"))
SLIP_LEAD_BANDS = ((2000, 3000, "2,000-2,999"), (3000, 5000, "3,000-4,999"), (5000, 8000, "5,000-7,999"), (8000, None, "8,000+"))
LEAGUE_CODES = ("LCK", "LEC", "LTA", "LCS")


def _read_games(path):
    games = []
    with Path(path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if line.strip():
                try:
                    games.append(normalize_game(json.loads(line)))
                except json.JSONDecodeError as error:
                    raise ValueError(f"Invalid game JSON on line {line_number} of {path}: {error}") from error
    return games


def _sample_games(directory):
    feed_directory = directory / "feeds"
    write_sample(feed_directory)
    games = []
    for path in sorted(feed_directory.glob("*.jsonl")):
        games.extend(read_series(path))
    return games


def _slip_text(slip):
    deaths = len(slip.get("deaths", []))
    taken = []
    tower_count = 0
    for event in slip.get("taken", []):
        event_kind = event.get("kind")
        if event_kind == "tower":
            tower_count += 1
            continue
        kind = {
            "baron": "Baron",
            "dragon": "Dragon",
            "elder": "Elder dragon",
            "atakhan": "Atakhan",
            "herald": "Rift Herald",
        }.get(event_kind, event_kind or "objective")
        if kind not in taken:
            taken.append(kind)
    reasons = []
    if deaths:
        count = {
            1: "one", 2: "two", 3: "three", 4: "four", 5: "five",
            6: "six", 7: "seven", 8: "eight", 9: "nine",
        }.get(deaths, f"{deaths:,}")
        reasons.append(f"{count} {'player' if deaths == 1 else 'players'}")
    reasons.extend(taken)
    if tower_count:
        tower_text = {
            1: "a tower", 2: "two towers", 3: "three towers", 4: "four towers",
            5: "five towers", 6: "six towers", 7: "seven towers", 8: "eight towers", 9: "nine towers",
        }.get(tower_count, f"{tower_count:,} towers")
        reasons.append(tower_text)
    if not reasons:
        loss = "Lost no players or objectives."
    else:
        loss = f"Lost {', '.join(reasons[:-1])} and {reasons[-1]}." if len(reasons) > 1 else f"Lost {reasons[0]}."
    lead = ""
    if slip.get("lead_before") is not None and slip.get("lead_after") is not None:
        def describe(value):
            if value == 0:
                return "even"
            return f"{abs(value):,} {'ahead' if value > 0 else 'behind'}"

        lead = f"From {describe(slip['lead_before'])} to {describe(slip['lead_after'])}. "
    return f"{lead}{loss} {slip['lost']:,} gold in 90 seconds."


def _team_file_name(team_id):
    return f"team-{quote(str(team_id), safe='-_.')}.json"


def _game_season(game):
    value = game.get("date") or game.get("season") or game.get("year")
    try:
        return int(str(value)[:4])
    except (TypeError, ValueError):
        return None


def _league_codes(games):
    labels = " ".join(str(game.get("event") or "") for game in games).upper()
    return [code for code in LEAGUE_CODES if re.search(rf"(?<![A-Z0-9]){code}(?![A-Z0-9])", labels)]


def _compact_frames(frames, game):
    player_order = list(game.get("players", {}))
    team_order = list(game.get("teams", {}))
    compact = []
    for frame in frames:
        row = {
            "t": frame["t"],
            "p": [
                [position.get("x"), position.get("y"), position.get("alive")]
                for position in (frame.get("players", {}).get(player, {}) for player in player_order)
            ],
            "g": [frame.get("gold", {}).get(team) for team in team_order],
        }
        if frame.get("events"):
            row["e"] = frame["events"]
        compact.append(row)
    return compact


def _validate_replay_frames(frames, match, replay_label):
    player_order = match.get("player_order", [])
    team_order = match.get("team_order", [])
    if len(player_order) != 10 or len(match.get("players", {})) != 10:
        raise ValueError(f"Invalid stored replay {replay_label}: expected ten players in its roster")
    if len(team_order) != 2 or len(match.get("teams", {})) != 2:
        raise ValueError(f"Invalid stored replay {replay_label}: expected two teams in its roster")
    if player_order != list(match["players"]) or team_order != list(match["teams"]):
        raise ValueError(f"Invalid stored replay {replay_label}: frame order does not match its roster order")
    if not frames:
        raise ValueError(f"Invalid stored replay {replay_label}: it has no frames")
    if not any(frame.get("e") for frame in frames):
        raise ValueError(f"Invalid stored replay {replay_label}: it has no events")
    for frame_index, frame in enumerate(frames, start=1):
        if len(frame.get("p", [])) != len(player_order):
            raise ValueError(f"Invalid stored replay {replay_label}: frame {frame_index} does not match its player roster order")
        if len(frame.get("g", [])) != len(team_order) or any(value is None for value in frame["g"]):
            raise ValueError(f"Invalid stored replay {replay_label}: frame {frame_index} must have two gold values in team roster order")


def _lead_slip_cells(games):
    result = []
    for period_start, period_end, period_label in LEAD_PERIODS:
        for lead_start, lead_end, lead_label in SLIP_LEAD_BANDS:
            result.append({
                "time": period_label,
                "lead": lead_label,
                "observations": 0,
                "slips": 0,
                "slip_chance": 0,
                "games": 0,
                "slip_games": 0,
                "games_lost": 0,
                "loss_sample_games": 0,
                "loss_share": 0,
                "_observed_games": set(),
                "_slip_games": set(),
            })
    cells = {(cell["time"], cell["lead"]): cell for cell in result}
    for game_index, game in enumerate(games):
        length = int(game.get("length", 0) or 0)
        game_id = str(game.get("game_id") or f"__game_{game_index}")
        for team in game.get("teams", {}):
            team_id = str(team)
            won = game.get("winner") is not None and str(game.get("winner")) == team_id
            for second in range(12 * 60, max(12 * 60, length - SLIP_WINDOW + 1), 30):
                lead = lead_at(game, team_id, second)
                if lead < LEAD_THRESHOLD:
                    continue
                period = next((label for start, end, label in LEAD_PERIODS if second >= start and (end is None or second < end)), None)
                band = next((label for start, end, label in SLIP_LEAD_BANDS if lead >= start and (end is None or lead < end)), None)
                if period is None or band is None:
                    continue
                cell = cells[(period, band)]
                cell["observations"] += 1
                cell["_observed_games"].add((game_id, team_id))
                slipped = lead - lead_at(game, team_id, second + SLIP_WINDOW) >= SLIP_DROP
                if slipped:
                    cell["slips"] += 1
                    lost = None if game.get("winner") is None else not won
                    cell["_slip_games"].add((game_id, team_id, lost))
    for cell in result:
        cell["games"] = len(cell.pop("_observed_games"))
        slipping_games = cell.pop("_slip_games")
        cell["slip_games"] = len({(game, team) for game, team, _ in slipping_games})
        known_results = {(game, team, lost) for game, team, lost in slipping_games if lost is not None}
        cell["loss_sample_games"] = len({(game, team) for game, team, _ in known_results})
        cell["games_lost"] = sum(lost for _, _, lost in known_results if lost)
        cell["slip_chance"] = cell["slips"] / cell["observations"] if cell["observations"] else 0
        cell["loss_share"] = cell["games_lost"] / cell["loss_sample_games"] if cell["loss_sample_games"] else 0
    return result


def _period_summary(games, team_id=None):
    result = [{"period": label, "slips": 0, "lead_minutes": 0} for _, _, label in LEAD_PERIODS]
    entries = (
        (game, str(team))
        for game in games
        for team in game.get("teams", {})
        if team_id is None or str(team) == str(team_id)
    )
    for game, team in entries:
        length = game.get("length", 0)
        slips = find_slips(game, team)
        for slip in slips:
            for index, (start, end, _) in enumerate(LEAD_PERIODS):
                if slip["start"] >= start and (end is None or slip["start"] < end):
                    result[index]["slips"] += 1
                    break
        for index, (start, period_end, _) in enumerate(LEAD_PERIODS):
            end = min(length - SLIP_WINDOW, period_end if period_end is not None else length)
            if end <= start:
                continue
            changes = sorted({row[0] for row in game.get("gold", []) if start < row[0] < end})
            cursor = start
            elapsed = 0
            for change in changes:
                if lead_at(game, team, cursor) >= LEAD_THRESHOLD:
                    elapsed += change - cursor
                cursor = change
            if lead_at(game, team, cursor) >= LEAD_THRESHOLD:
                elapsed += end - cursor
            result[index]["lead_minutes"] += elapsed / 60
    for period in result:
        period["rate"] = period["slips"] * 10 / period["lead_minutes"] if period["lead_minutes"] else 0
    return result


def _slips_for_team(games, team_id, film_game_ids=None):
    slips = []
    matches = {}
    film_game_ids = film_game_ids or set()
    for game in games:
        teams = game.get("teams", {})
        info = teams.get(str(team_id))
        if not info:
            continue
        found_slips = find_slips(game, team_id)
        game_key = str(game.get("game_id"))
        if not found_slips and game_key not in film_game_ids:
            continue
        opponent_id = next((str(other) for other in teams if str(other) != str(team_id)), None)
        opponent = teams.get(opponent_id, {}) if opponent_id is not None else {}
        metadata = {
            str(player_id): {
                "name": player.get("name"),
                "champion": player.get("champion"),
                "team": str(player.get("team")),
                "side": teams.get(str(player.get("team")), {}).get("side"),
            }
            for player_id, player in game.get("players", {}).items()
        }
        team_names = {
            str(other_id): {"name": other.get("name") or str(other_id), "side": other.get("side")}
            for other_id, other in teams.items()
        }
        matches[game_key] = {
            "teams": team_names,
            "players": metadata,
            "player_order": list(metadata),
            "team_order": list(team_names),
            "towers": [
                {"t": event.get("t"), "tower": event.get("tower")}
                for event in game.get("events", [])
                if event.get("kind") == "tower" and event.get("tower")
            ],
        }
        for found in found_slips:
            slip = {
                "opponent_id": opponent_id,
                "opponent": opponent.get("name") or "Unknown opponent",
                "date": game.get("date"),
                "event": game.get("event") or game.get("series_id"),
                "stage": game.get("stage"),
                "game": game.get("number"),
                "game_id": game.get("game_id"),
                "side": info.get("side"),
                "start": found["start"],
                "lead_before": found["lead_before"],
                "lead_after": found["lead_after"],
                "lost": found["lost"],
                "kind": found["kind"],
                "deaths": found["deaths"],
                "taken": found["taken"],
                "won": found["won"],
                "text": _slip_text(found),
                "_game": game,
            }
            slips.append(slip)
    return slips, matches


def _baron_film(games, moments, team_id):
    game_by_id = {str(game.get("game_id")): game for game in games if game.get("game_id") is not None}
    found = {}
    for moment in moments:
        if moment["team"] != str(team_id) or moment["headcount"] != "4v5" or moment["outcome"] != "opponent":
            continue
        key = (moment["game_id"], moment["taken_at"])
        if key in found and found[key]["moment_at"] >= moment["t"]:
            continue
        game = game_by_id.get(moment["game_id"])
        if not game:
            continue
        team_info = game.get("teams", {}).get(str(team_id), {})
        opponent_id = next((str(other) for other in game.get("teams", {}) if str(other) != str(team_id)), None)
        opponent = game.get("teams", {}).get(opponent_id, {}) if opponent_id else {}
        taken_at = moment["taken_at"]
        found[key] = {
            "opponent_id": opponent_id,
            "opponent": opponent.get("name") or "Unknown opponent",
            "date": game.get("date"),
            "event": game.get("event") or game.get("series_id"),
            "stage": game.get("stage"),
            "game": game.get("number"),
            "game_id": game.get("game_id"),
            "side": team_info.get("side"),
            "start": taken_at,
            "taken_at": taken_at,
            "markers": {"baron_take": taken_at},
            "lead_before": moment["lead"],
            "lead_after": moment["lead"],
            "lost": 0,
            "kind": "baron-down",
            "deaths": [],
            "taken": [{"t": taken_at, "kind": "baron", "team": opponent_id}],
            "won": game.get("winner") is not None and str(game.get("winner")) == str(team_id),
            "text": (
                f"{opponent.get('name') or 'The opponent'} took Baron at "
                f"{taken_at // 60}:{taken_at % 60:02d}. At {moment['t'] // 60}:{moment['t'] % 60:02d} "
                f"{team_info.get('name') or 'your team'} had four alive against five."
            ),
            "moment_at": moment["t"],
            "_game": game,
        }
    film = sorted(found.values(), key=lambda item: (item.get("date") or "", item.get("game") or 0, item["taken_at"]), reverse=True)
    for item in film:
        item.pop("moment_at", None)
    for item in film[:3]:
        item["frames"] = replay_window(
            item["_game"],
            max(0, item["taken_at"] - 15),
            item["taken_at"] + 15,
            interval=6,
        )
    for item in film[3:]:
        item.pop("_game", None)
    return film


def _episode_film(games, episodes, team_id):
    game_by_id = {str(game.get("game_id")): game for game in games if game.get("game_id") is not None}
    team_episodes = [
        {**episode, "game": episode.get("number"), "start": episode["t"]}
        for episode in episodes
        if episode["team"] == str(team_id)
    ]
    newest_first = lambda item: (item.get("date") or "", item.get("game") or 0, item["t"])
    team_episodes.sort(key=newest_first, reverse=True)
    team_episodes.sort(key=lambda item: (item["group"] != "second" or item["outcome"] != "opponent"))
    priorities = (("second", "opponent", 3), ("traded", "leader", 1))
    replay_candidates = []
    for group, outcome, limit in priorities:
        candidates = sorted(
            (item for item in team_episodes if item["group"] == group and item["outcome"] == outcome),
            key=newest_first,
            reverse=True,
        )
        replay_candidates.extend(candidates[:limit])
    replay_candidates.extend(sorted(team_episodes, key=newest_first, reverse=True))
    selected = []
    selected_keys = set()
    for item in replay_candidates:
        key = (item["game_id"], item.get("date"), item.get("game"), item["t"], item["team"])
        if key in selected_keys:
            continue
        selected.append(item)
        selected_keys.add(key)
        if len(selected) == 4:
            break
    for item in team_episodes:
        game = game_by_id.get(str(item["game_id"]))
        if not game:
            continue
        if item not in selected:
            continue
        end = item["taken_at"] + 10 if item["taken_at"] is not None else item["t"] + 80
        item["_game"] = game
        item["_frames"] = replay_window(game, max(0, item["t"] - 15), end)
    return team_episodes


def _baron_headcounts(moments):
    result = {}
    for headcount in ("5v5", "4v5", "5v4"):
        rows = [moment for moment in moments if moment["headcount"] == headcount]
        opponent_takes = sum(moment["outcome"] == "opponent" for moment in rows)
        leader_takes = sum(moment["outcome"] == "leader" for moment in rows)
        result[headcount] = {
            "moments": len(rows),
            "games": len({moment["game_id"] for moment in rows}),
            "opponent_takes": opponent_takes,
            "opponent_barons": len({
                (moment["game_id"], moment["taken_at"])
                for moment in rows
                if moment["outcome"] == "opponent"
            }),
            "leader_takes": leader_takes,
            "leader_barons": len({
                (moment["game_id"], moment["taken_at"])
                for moment in rows
                if moment["outcome"] == "leader"
            }),
            "nobody": sum(moment["outcome"] == "nobody" for moment in rows),
            "opponent_rate": opponent_takes / len(rows) if rows else 0,
            "leader_rate": leader_takes / len(rows) if rows else 0,
        }
    return result


def _encode(data):
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")


def _project_stats():
    docs_directory = ROOT / "docs" / "junie"
    tests_directory = ROOT / "tests"
    steps = sum(bool(re.fullmatch(r"p\d+\.txt", path.name)) for path in docs_directory.iterdir())
    python_tests = sum(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
        for path in tests_directory.glob("test_*.py")
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
    )
    node_tests = sum(
        len(re.findall(r"(?m)^\s*test\s*\(", path.read_text(encoding="utf-8")))
        for path in tests_directory.glob("*.mjs")
    )
    return {"steps": steps, "tests": python_tests + node_tests}


def build_data(games, output_directory, minimum_games_led=10, replays=None, invented=False, resamples=None):
    """Write the static index and team data for the web app."""
    if resamples is not None and (not isinstance(resamples, int) or resamples < 1):
        raise ValueError("resamples must be a positive integer")
    if replays is None:
        replays = 10
    if replays < 0:
        raise ValueError("--replays must be zero or greater")

    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)
    rows = team_table(games)
    baron_analysis = analyze_baron(games, bootstrap_resamples=500 if resamples is None else resamples)
    baron_moments = baron_analysis["moments"]
    episode_analysis = analyze_episodes(games, bootstrap_resamples=500 if resamples is None else resamples)
    episodes = episode_analysis["episodes_data"]
    league = next(row for row in rows if row["team"] == "league")
    eligible = [row for row in rows if row["team"] != "league" and row["games_led"] >= minimum_games_led]
    eligible.sort(key=lambda row: (row["name"].casefold(), str(row["team"])))

    teams = []
    for row in eligible:
        team_id = str(row["team"])
        team_film_moments = [
            moment for moment in baron_moments
            if moment["team"] == team_id and moment["headcount"] == "4v5" and moment["outcome"] == "opponent"
        ]
        film_game_ids = {moment["game_id"] for moment in team_film_moments}
        episode_film = _episode_film(games, episodes, team_id)
        film_game_ids.update(item["game_id"] for item in episode_film if "_frames" in item)
        slips, matches = _slips_for_team(games, team_id, film_game_ids)
        slips.sort(key=lambda slip: (slip.get("date") or "", slip.get("game") or 0, slip["start"]), reverse=True)
        film = _baron_film(games, baron_moments, team_id)

        candidates = sorted(
            slips,
            key=lambda slip: (-slip["lost"], slip.get("date") or "", slip.get("game") or 0, slip["start"]),
        )
        distinct = []
        seen_games = set()
        if replays:
            selected = set()
            for kind in SLIP_KINDS:
                candidate = next((
                    slip for slip in candidates
                    if slip["kind"] == kind and id(slip) not in selected and slip.get("game_id") not in seen_games
                ), None)
                if candidate is None:
                    candidate = next((slip for slip in candidates if slip["kind"] == kind and id(slip) not in selected), None)
                if candidate is None:
                    continue
                selected.add(id(candidate))
                seen_games.add(candidate.get("game_id"))
                distinct.append((candidate, candidate["_game"]))
                if len(distinct) >= replays:
                    break
            for slip in candidates:
                if len(distinct) >= replays:
                    break
                if id(slip) in selected:
                    continue
                game_id = slip.get("game_id")
                if game_id in seen_games:
                    continue
                seen_games.add(game_id)
                selected.add(id(slip))
                distinct.append((slip, slip["_game"]))
            for slip in candidates:
                if len(distinct) >= replays:
                    break
                if id(slip) in selected:
                    continue
                selected.add(id(slip))
                distinct.append((slip, slip["_game"]))

        for slip in slips:
            slip.pop("_game", None)

        team_path = output / _team_file_name(team_id)
        base = {
            "team": team_id,
            "name": row["name"],
            "games": matches,
            "slips": slips,
            "baron_film": film,
            "episodes": episode_film,
        }
        film_games = {id(item): item.pop("_game", None) for item in film}
        film_frames = [(item, item.pop("frames")) for item in film if "frames" in item]
        episode_games = {id(item): item.pop("_game", None) for item in episode_film}
        episode_frames = [(item, item.pop("_frames")) for item in episode_film if "_frames" in item]
        replay_game_ids = {str(slip.get("game_id")) for slip, _ in distinct}
        replay_game_ids.update(str(item.get("game_id")) for item, _ in film_frames)
        replay_game_ids.update(str(item.get("game_id")) for item, _ in episode_frames)
        base["games"] = {game_id: match for game_id, match in matches.items() if game_id in replay_game_ids}
        payload = _encode(base)
        if len(payload) >= TEAM_FILE_LIMIT:
            raise ValueError(f"Team file without replay frames exceeds 400 KB: {team_path}")
        for item, frames in film_frames:
            game = film_games.get(id(item))
            if not game or not game.get("players") or not game.get("teams"):
                raise ValueError(f"Baron replay for game {item.get('game_id')} is missing its source game")
            item["frames"] = _compact_frames(frames, game)
            candidate_payload = _encode(base)
            if len(candidate_payload) >= TEAM_FILE_LIMIT:
                del item["frames"]
            else:
                payload = candidate_payload
        for item, frames in episode_frames:
            game = episode_games.get(id(item))
            if not game or not game.get("players") or not game.get("teams"):
                raise ValueError(f"Episode replay for game {item.get('game_id')} is missing its source game")
            item["frames"] = _compact_frames(frames, game)
            candidate_payload = _encode(base)
            if len(candidate_payload) >= TEAM_FILE_LIMIT:
                del item["frames"]
            else:
                payload = candidate_payload
        for slip, game in distinct:
            replay_frames = replay(game, slip)
            if not any(frame.get("events") for frame in replay_frames):
                continue
            frames = _compact_frames(replay_frames, game)
            slip["frames"] = frames
            candidate_payload = _encode(base)
            if len(candidate_payload) >= TEAM_FILE_LIMIT:
                del slip["frames"]
            else:
                payload = candidate_payload

        for replay_item in [*slips, *film, *episode_film]:
            frames = replay_item.get("frames")
            if frames:
                game_id = str(replay_item.get("game_id"))
                _validate_replay_frames(frames, matches[game_id], f"for game {game_id}")

        team_path.write_bytes(payload)
        episode_summary = episode_analysis["by_team"].get(team_id, {})
        teams.append({
            "team": row["team"],
            "name": row["name"],
            "games_led": row["games_led"],
            "led_lost": row["led_lost"],
            "slips": row["slips"],
            "rate": row["rate"],
            "kinds": row["kinds"],
            "episode_summary": {
                "episodes": episode_summary.get("episodes", 0),
                "by_group": {
                    group: {
                        field: counts.get(field, 0)
                        for field in ("episodes", "opponent_takes", "leader_takes")
                    }
                    for group, counts in episode_summary.get("by_group", {}).items()
                },
            },
            "file": team_path.name,
        })

    proof = analyze_proof(games, resamples=resamples)
    baron_public = {
        "headcounts": baron_analysis["headcounts"],
        "adjusted": baron_analysis["adjusted"],
        "by_season": baron_analysis["by_season"],
    }
    index = {
        "seasons": sorted({season for game in games if (season := _game_season(game)) is not None}),
        "leagues": _league_codes(games),
        "league": {
            "games_led": league["games_led"],
            "led_lost": league["led_lost"],
            "rate": league["rate"],
            "kind_outcomes": league["kind_outcomes"],
        },
        "teams": teams,
        "proof": proof,
        "lessons": {
            "baron": baron_public,
            "episodes": {
                "summary": episode_analysis["summary"],
                "by_group": episode_analysis["by_group"],
                "comparison_cells": episode_analysis["comparison_cells"],
                "comparison_marginals": episode_analysis["comparison_marginals"],
                "adjusted": episode_analysis["adjusted"],
                "by_season": episode_analysis["by_season"],
            },
            "lead_slips": _lead_slip_cells(games),
        },
        "invented": invented,
        "project_stats": _project_stats(),
    }
    index_path = output / "index.json"
    index_path.write_bytes(_encode(index))
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the static NoThrow web data.")
    parser.add_argument("--sample", action="store_true", help="build NoThrow invented sample data under web/sample")
    parser.add_argument("--replays", type=int, help="up to this many replays per team, prioritizing each slip kind (default: 10)")
    parser.add_argument("--input", type=Path, help="normalized games JSONL (defaults to cache/games.jsonl)")
    parser.add_argument("--output", type=Path, help="output directory (defaults to web/data or web/sample)")
    args = parser.parse_args(argv)
    if args.replays is not None and args.replays < 0:
        parser.error("--replays must be zero or greater")

    output = args.output or ROOT / "web" / ("sample" if args.sample else "data")
    if args.sample:
        with tempfile.TemporaryDirectory(prefix="nothrow-sample-", dir=ROOT) as temporary:
            games = _sample_games(Path(temporary))
    else:
        input_path = args.input or ROOT / "cache" / "games.jsonl"
        if not input_path.is_file():
            parser.error(f"normalized games file not found: {input_path} (run nothrow.ingest first)")
        games = _read_games(input_path)

    result = build_data(
        games,
        output,
        minimum_games_led=SAMPLE_MINIMUM_GAMES if args.sample else 10,
        replays=args.replays,
        invented=args.sample,
    )
    print(f"Wrote {len(result['teams'])} teams and league summary to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
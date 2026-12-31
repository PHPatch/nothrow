import argparse
import json
import math
import tempfile
from pathlib import Path
from urllib.parse import quote

from .feed import read_series
from .proof import analyze_proof
from .sample import write_sample
from .slips import LEAD_THRESHOLD, SLIP_KINDS, find_slips, lead_at, replay, team_table


ROOT = Path(__file__).resolve().parents[1]
TEAM_FILE_LIMIT = 400_000
SAMPLE_MINIMUM_GAMES = 5
LEAD_PERIODS = ((720, 1200, "12-20"), (1200, 1500, "20-25"), (1500, 1800, "25-30"), (1800, None, "30+"))
SLIP_LOSS_BANDS = ((0, 1500, "Before 25:00"), (1500, 1800, "25:00–29:59"), (1800, None, "30:00 and later"))


def _read_games(path):
    games = []
    with Path(path).open(encoding="utf-8") as source:
        for line_number, line in enumerate(source, 1):
            if line.strip():
                try:
                    games.append(json.loads(line))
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


def _two_proportion_p(first_lost, first_games, second_lost, second_games):
    if not first_games or not second_games:
        return 1.0
    pooled = (first_lost + second_lost) / (first_games + second_games)
    standard_error = math.sqrt(pooled * (1 - pooled) * (1 / first_games + 1 / second_games))
    if not standard_error:
        return 1.0
    z_score = (first_lost / first_games - second_lost / second_games) / standard_error
    return math.erfc(abs(z_score) / math.sqrt(2))


def _lesson_headline(kind_outcomes):
    objective = kind_outcomes.get("caught-objective", {})
    caught = kind_outcomes.get("caught", {})
    p_value = _two_proportion_p(
        objective.get("games_lost", 0), objective.get("games", 0),
        caught.get("games_lost", 0), caught.get("games", 0),
    )
    if (
        objective.get("games", 0)
        and caught.get("games", 0)
        and objective.get("loss_share", 0) > caught.get("loss_share", 0)
        and p_value < 0.05
    ):
        text = (
            "Caught just before an objective: teams went on to lose "
            f"{objective['loss_share']:.0%} of those games ({objective['games_lost']:,} of {objective['games']:,}); "
            f"caught somewhere else, {caught['loss_share']:.0%} ({caught['games_lost']:,} of {caught['games']:,})."
        )
        return {"special": True, "kind": "caught-objective", "p": p_value, "text": text}

    available = [
        (kind, kind_outcomes.get(kind, {}))
        for kind in SLIP_KINDS
        if kind_outcomes.get(kind, {}).get("games", 0)
    ]
    if not available:
        return {"special": False, "kind": None, "p": p_value, "text": "No slip kinds were recorded."}
    kind, outcome = max(available, key=lambda item: item[1]["loss_share"])
    label = {
        "fight": "Lost a fight",
        "caught-objective": "Caught just before an objective",
        "caught": "Caught somewhere else",
        "objective": "Gave up an objective",
        "map": "Lost map ground",
    }[kind]
    return {
        "special": False,
        "kind": kind,
        "p": p_value,
        "text": (
            f"{label}: teams went on to lose {outcome['loss_share']:.0%} of those games "
            f"({outcome['games_lost']:,} of {outcome['games']:,}; {outcome['slips']:,} slips)."
        ),
    }


def _slip_time_outcomes(games):
    result = [
        {
            "band": label,
            **{
                kind: {"games": 0, "games_lost": 0, "loss_share": 0}
                for kind in ("caught-objective", "caught")
            },
        }
        for _, _, label in SLIP_LOSS_BANDS
    ]
    for game in games:
        for team_id in game.get("teams", {}):
            team_id = str(team_id)
            won = game.get("winner") is not None and str(game.get("winner")) == team_id
            seen = set()
            for slip in find_slips(game, team_id):
                if slip["kind"] not in {"caught-objective", "caught"}:
                    continue
                for index, (start, end, _) in enumerate(SLIP_LOSS_BANDS):
                    if slip["start"] >= start and (end is None or slip["start"] < end):
                        seen.add((slip["kind"], index))
                        break
            for kind, index in seen:
                result[index][kind]["games"] += 1
                result[index][kind]["games_lost"] += int(not won)
    for band in result:
        for kind in ("caught-objective", "caught"):
            outcome = band[kind]
            outcome["loss_share"] = outcome["games_lost"] / outcome["games"] if outcome["games"] else 0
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
            end = min(length, period_end if period_end is not None else length)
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


def _slips_for_team(games, team_id):
    slips = []
    matches = {}
    for game in games:
        teams = game.get("teams", {})
        info = teams.get(str(team_id))
        if not info:
            continue
        found_slips = find_slips(game, team_id)
        if not found_slips:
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
        game_key = str(game.get("game_id"))
        matches[game_key] = {
            "teams": team_names,
            "players": metadata,
            "towers": [
                {"t": event.get("t"), "tower": event.get("tower")}
                for event in game.get("events", [])
                if event.get("kind") == "tower" and event.get("tower")
            ],
        }
        for found in found_slips:
            slip = {
                "opponent": opponent.get("name") or (opponent_id or "Unknown opponent"),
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


def _encode(data):
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True) + "\n").encode("utf-8")


def build_data(games, output_directory, minimum_games_led=10, replays=None, invented=False):
    """Write the static index and team data for the web app."""
    if replays is None:
        replays = 2 if invented else 6
    if replays < 0:
        raise ValueError("--replays must be zero or greater")

    output = Path(output_directory)
    output.mkdir(parents=True, exist_ok=True)
    rows = team_table(games)
    league = next(row for row in rows if row["team"] == "league")
    eligible = [row for row in rows if row["team"] != "league" and row["games_led"] >= minimum_games_led]
    eligible.sort(key=lambda row: (row["name"].casefold(), str(row["team"])))

    teams = []
    for row in eligible:
        team_id = str(row["team"])
        slips, matches = _slips_for_team(games, team_id)
        slips.sort(key=lambda slip: (slip.get("date") or "", slip.get("game") or 0, slip["start"]), reverse=True)

        candidates = sorted(
            slips,
            key=lambda slip: (-slip["lost"], slip.get("date") or "", slip.get("game") or 0, slip["start"]),
        )
        distinct = []
        seen_games = set()
        if replays:
            for slip in candidates:
                game_id = slip.get("game_id")
                if game_id in seen_games:
                    continue
                seen_games.add(game_id)
                distinct.append((slip, slip["_game"]))
                if len(distinct) >= replays:
                    break

        for slip in slips:
            slip.pop("_game", None)

        team_path = output / _team_file_name(team_id)
        base = {"team": team_id, "name": row["name"], "games": matches, "slips": slips}
        payload = _encode(base)
        if len(payload) >= TEAM_FILE_LIMIT:
            raise ValueError(f"Team file without replay frames exceeds 400 KB: {team_path}")
        for slip, game in distinct:
            frames = replay(game, slip)
            slip["frames"] = frames
            candidate_payload = _encode(base)
            if len(candidate_payload) >= TEAM_FILE_LIMIT:
                del slip["frames"]
            else:
                payload = candidate_payload

        team_path.write_bytes(payload)
        last_game = max(
            (game.get("date") or "" for game in games if team_id in game.get("teams", {})),
            default="",
        )
        teams.append({**row, "last_game": last_game or None, "file": team_path.name})

    proof = analyze_proof(games)
    index = {
        "league": {**league, "periods": _period_summary(games)},
        "teams": [{**team, "periods": _period_summary(games, team["team"])} for team in teams],
        "proof": proof,
        "lessons": {
            "headline": _lesson_headline(league["kind_outcomes"]),
            "time_bands": _slip_time_outcomes(games),
            "adjusted": proof["caught_adjustment"],
        },
        "invented": invented,
    }
    index_path = output / "index.json"
    index_path.write_bytes(_encode(index))
    return index


def main(argv=None):
    parser = argparse.ArgumentParser(description="Build the static Hold the Lead web data.")
    parser.add_argument("--sample", action="store_true", help="build invented sample data under web/sample")
    parser.add_argument("--replays", type=int, help="frames to include for each team's biggest distinct-game drops")
    parser.add_argument("--input", type=Path, help="normalized games JSONL (defaults to cache/games.jsonl)")
    parser.add_argument("--output", type=Path, help="output directory (defaults to web/data or web/sample)")
    args = parser.parse_args(argv)
    if args.replays is not None and args.replays < 0:
        parser.error("--replays must be zero or greater")

    output = args.output or ROOT / "web" / ("sample" if args.sample else "data")
    if args.sample:
        with tempfile.TemporaryDirectory(prefix="holdlead-sample-", dir=ROOT) as temporary:
            games = _sample_games(Path(temporary))
    else:
        input_path = args.input or ROOT / "cache" / "games.jsonl"
        if not input_path.is_file():
            parser.error(f"normalized games file not found: {input_path} (run holdlead.ingest first)")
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
import csv
import io
import json
from datetime import datetime
from pathlib import Path


MIN_GAME_SECONDS = 15 * 60
OBJECTIVE_TYPES = {
    "player-completed-slayBaron": "baron",
    "player-completed-slayDragon": "dragon",
    "player-completed-slayElderDragon": "elder",
    "player-completed-slayRuinousAtakhan": "atakhan",
    "player-completed-slayVoraciousAtakhan": "atakhan",
    "player-completed-slayThornboundAtakhan": "atakhan",
    "player-completed-slayRiftHerald": "herald",
}


def _id(value):
    return None if value is None else str(value)


def _merge_partial(previous, incoming, full=False):
    if full or not isinstance(previous, dict) or not isinstance(incoming, dict):
        return incoming

    merged = previous
    for key, value in incoming.items():
        old_value = merged.get(key)
        if isinstance(value, dict):
            if isinstance(old_value, dict):
                _merge_partial(old_value, value)
            else:
                merged[key] = value
        elif isinstance(value, list) and value and all(isinstance(item, dict) and "id" in item for item in value):
            old_items = old_value if isinstance(old_value, list) else []
            items = {str(item["id"]): item for item in old_items if isinstance(item, dict) and "id" in item}
            for item in value:
                item_id = str(item["id"])
                if item_id not in items:
                    items[item_id] = item
                    old_items.append(item)
                else:
                    _merge_partial(items[item_id], item)
            if not isinstance(old_value, list):
                merged[key] = old_items
        else:
            merged[key] = value
    return merged


def _series_metadata(path):
    path = Path(path)
    for parent in path.parents:
        csv_path = parent / "series.csv"
        if not csv_path.is_file():
            continue
        with csv_path.open("r", encoding="utf-8", newline="") as source:
            return {
                _id(row.get("series_id")): row
                for row in csv.DictReader(source)
                if row.get("series_id") is not None
            }
    return {}


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return str(value)[:10]


def normalize_game(game):
    players = game.get("players")
    if not isinstance(players, dict):
        return game
    for player in players.values():
        if isinstance(player, dict) and isinstance(player.get("name"), str):
            player["name"] = player["name"].strip()
    if len(players) > 10:
        retained = {
            player_id: player
            for player_id, player in players.items()
            if not isinstance(player, dict) or str(player.get("champion") or "").strip()
        }
        removed = set(players) - set(retained)
        game["players"] = players = retained
        if removed and isinstance(game.get("pos"), list):
            game["pos"] = [row for row in game["pos"] if len(row) < 2 or str(row[1]) not in removed]
    return game


def _read_lines(path):
    path = Path(path)
    if path.suffix != ".zst":
        with path.open("r", encoding="utf-8") as source:
            yield from source
        return

    try:
        import zstandard
    except ImportError as error:
        raise RuntimeError("Reading .zst feeds requires the zstandard package") from error

    with path.open("rb") as source:
        reader = zstandard.ZstdDecompressor().stream_reader(source)
        with io.TextIOWrapper(reader, encoding="utf-8") as text:
            yield from text


def _game_id_from_state(state):
    if not isinstance(state, dict):
        return None
    game = state.get("game")
    if isinstance(game, dict) and game.get("id") is not None:
        return _id(game["id"])
    return _id(state.get("gameId"))


def _event_game_id(event, touched, current_game, known_games):
    candidate = event.get("gameId") or event.get("game_id")
    if candidate is None and isinstance(event.get("game"), dict):
        candidate = event["game"].get("id")
    if candidate is not None and _id(candidate) in known_games:
        return _id(candidate)

    if event.get("type") == "team-won-game":
        target = event.get("target") or {}
        candidate = target.get("id")
        if candidate is not None and _id(candidate) in known_games:
            return _id(candidate)

    for subject in (event.get("target") or {}, event.get("actor") or {}):
        candidate = _game_id_from_state(subject.get("state"))
        if candidate is not None and candidate in known_games:
            return candidate

    if touched:
        return touched[-1]
    if len(known_games) == 1:
        return next(iter(known_games))
    return current_game


def _sample_state(game, second, gold_previous, gold_rows, position_previous, position_rows):
    gold = {}
    for team in game.get("teams", []):
        team_id = _id(team.get("id"))
        side = team.get("side")
        if team_id is None:
            continue
        if side in {"blue", "red"}:
            value = _number(team.get("totalMoneyEarned"))
            if value is not None:
                gold[side] = value

        for player in team.get("players", []):
            player_id = _id(player.get("id"))
            position = player.get("position") or {}
            x = _number(position.get("x"))
            y = _number(position.get("y"))
            if player_id is None or x is None or y is None:
                continue
            alive = bool(player.get("alive", True))
            value = (x, y, alive)
            previous = position_previous.get(player_id)
            if previous is None or previous != value:
                position_rows.append([second, player_id, x, y, alive])
            position_previous[player_id] = value

    if "blue" in gold and "red" in gold:
        values = (gold["blue"], gold["red"])
        if values != gold_previous:
            gold_rows[second] = [second, *values]
            gold_previous = values
    return gold_previous


def _side_team_ids(game):
    return {
        team.get("side"): _id(team.get("id"))
        for team in game.get("teams", [])
        if team.get("side") in {"blue", "red"} and team.get("id") is not None
    }


def _team_for_player(game, player_id):
    if player_id is None:
        return None
    for team in game.get("teams", []):
        if any(_id(player.get("id")) == player_id for player in team.get("players", [])):
            return _id(team.get("id"))
    return None


def _event_record(event, second, game):
    event_type = event.get("type")
    actor = event.get("actor") or {}
    target = event.get("target") or {}
    actor_state = actor.get("state") or {}
    target_state = target.get("state") or {}
    team_id = _id(actor_state.get("teamId") or actor.get("teamId"))
    actor_id = _id(actor.get("id") or actor_state.get("id"))
    if team_id is None:
        team_id = _team_for_player(game, actor_id)

    if event_type == "player-killed-player":
        victim_id = _id(target.get("id") or target_state.get("id"))
        position = (target_state.get("game") or {}).get("position") or target_state.get("position")
        record = {
            "t": second,
            "kind": "kill",
            "team": team_id,
            "killer": actor_id,
            "victim": victim_id,
            "at": None,
        }
        if isinstance(position, dict) and ("x" in position or "y" in position):
            record["at"] = {key: position[key] for key in ("x", "y") if key in position}
        return record

    if event_type == "game-respawned-player":
        player_id = _id(target.get("id") or target_state.get("id"))
        if player_id is not None:
            return {"t": second, "kind": "respawn", "player": player_id}

    if event_type in {"player-destroyed-tower", "team-destroyed-tower"}:
        tower_id = _id(target.get("id") or target_state.get("id"))
        if team_id is None and event_type == "team-destroyed-tower":
            team_id = _id(actor.get("id"))
        if team_id is None and tower_id:
            lost_side = tower_id.split("-", 1)[0]
            taking_side = {"blue": "red", "red": "blue"}.get(lost_side)
            team_id = _side_team_ids(game).get(taking_side)
        return {"t": second, "kind": "tower", "team": team_id, "tower": tower_id}

    kind = OBJECTIVE_TYPES.get(event_type)
    if kind:
        by = actor_state.get("name")
        if by is None and actor_id is not None:
            for team in game.get("teams", []):
                for player in team.get("players", []):
                    if _id(player.get("id")) == actor_id:
                        by = player.get("name")
                        break
        return {"t": second, "kind": kind, "team": team_id or actor_id, "by": by}
    return None


def _dedupe_dragon_events(events):
    elder_events = {
        (event.get("t"), str(event.get("team")))
        for event in events
        if event.get("kind") == "elder"
    }
    return [
        event for event in events
        if event.get("kind") != "dragon" or (event.get("t"), str(event.get("team"))) not in elder_events
    ]


def _read_series_details(path):
    series_metadata = _series_metadata(path)
    game_states = {}
    game_order = []
    clocks = {}
    dates = {}
    winners = {}
    game_events = {}
    gold_rows = {}
    gold_previous = {}
    position_previous = {}
    position_rows = {}
    validity = {}
    seen_series = set()
    current_game = {}

    for line in _read_lines(path):
        if not line.strip():
            continue
        envelope = json.loads(line)
        series_id = _id(envelope.get("seriesId"))
        seen_series.add(series_id)
        occurred_date = _date(envelope.get("occurredAt"))
        events = envelope.get("events") or []
        if not events and envelope.get("seriesState"):
            events = [{"seriesState": envelope["seriesState"]}]

        for event in events:
            if not isinstance(event, dict):
                continue
            validity.setdefault(series_id, True)
            event_type = event.get("type")
            if event_type == "grid-invalidated-series":
                validity[series_id] = False
            elif event_type == "grid-validated-series":
                validity[series_id] = True

            state = event.get("seriesState")
            if state is None:
                state = envelope.get("seriesState")
            touched = []
            if isinstance(state, dict):
                full = bool(event.get("includesFullState", envelope.get("includesFullState", False)))
                for incoming in state.get("games", []):
                    if not isinstance(incoming, dict) or incoming.get("id") is None:
                        continue
                    game_id = _id(incoming["id"])
                    key = (series_id, game_id)
                    if key not in game_states:
                        game_order.append(key)
                        game_states[key] = {}
                        dates[key] = occurred_date
                    old_game = game_states[key]
                    old_clock = old_game.get("clock")
                    merged = _merge_partial(old_game, incoming, full)
                    if full and "clock" not in incoming and old_clock is not None:
                        merged["clock"] = old_clock
                    game_states[key] = merged
                    clock = (merged.get("clock") or {}).get("currentSeconds")
                    if clock is not None:
                        parsed_clock = _number(clock)
                        if parsed_clock is not None:
                            clocks[key] = parsed_clock
                    touched.append(game_id)
                    current_game[series_id] = game_id
                    if key not in gold_rows:
                        gold_rows[key] = {}
                        gold_previous[key] = None
                        position_previous[key] = {}
                        position_rows[key] = []
                    if key in clocks:
                        previous = _sample_state(
                            merged,
                            clocks[key],
                            gold_previous[key],
                            gold_rows[key],
                            position_previous[key],
                            position_rows[key],
                        )
                        gold_previous[key] = previous

            known = {game_id for item_series, game_id in game_order if item_series == series_id}
            game_id = _event_game_id(event, touched, current_game.get(series_id), known)
            if game_id is None:
                continue
            key = (series_id, game_id)
            second = clocks.get(key)
            if event_type == "team-won-game":
                actor = event.get("actor") or {}
                actor_state = actor.get("state") or {}
                winner = actor_state.get("teamId") or actor.get("id")
                if winner is not None:
                    winners[key] = _id(winner)
            if second is not None:
                record = _event_record(event, second, game_states.get(key, {}))
                if record is not None:
                    game_events.setdefault(key, []).append(record)

    records = []
    dropped = {"invalid_series": 0, "no_winner": 0, "short": 0}
    invalid_ids = {series_id for series_id in seen_series if not validity.get(series_id, True)}
    dropped["invalid_series"] = len(invalid_ids)
    game_numbers = {}
    next_number = {}
    for series_id, game_id in game_order:
        next_number[series_id] = next_number.get(series_id, 0) + 1
        game_numbers[(series_id, game_id)] = next_number[series_id]

    for key in game_order:
        series_id, game_id = key
        if series_id in invalid_ids:
            continue
        game = game_states[key]
        winner = winners.get(key)
        if winner is None:
            dropped["no_winner"] += 1
            continue
        length = clocks.get(key, 0)
        if length < MIN_GAME_SECONDS:
            dropped["short"] += 1
            continue

        teams = {}
        players = {}
        for team in game.get("teams", []):
            team_id = _id(team.get("id"))
            if team_id is None:
                continue
            teams[team_id] = {"name": team.get("name"), "side": team.get("side")}
            for player in team.get("players", []):
                player_id = _id(player.get("id"))
                if player_id is None:
                    continue
                character = player.get("character") or {}
                players[player_id] = {
                    "name": player.get("name"),
                    "team": team_id,
                    "champion": character.get("name"),
                }

        records.append(
            normalize_game({
                "series_id": series_id,
                "event": series_metadata.get(series_id, {}).get("event"),
                "stage": series_metadata.get(series_id, {}).get("stage"),
                "game_id": game_id,
                "number": _number(game.get("sequenceNumber")) or game_numbers[key],
                "date": dates.get(key),
                "teams": teams,
                "players": players,
                "winner": winner,
                "length": length,
                "gold": [gold_rows.get(key, {})[second] for second in sorted(gold_rows.get(key, {}))],
                "events": _dedupe_dragon_events(game_events.get(key, [])),
                "pos": position_rows.get(key, []),
            })
        )
    return records, dropped


def read_series(path):
    """Read and normalize the games in one JSONL or JSONL.ZST series feed."""
    return _read_series_details(path)[0]
from bisect import bisect_right


LEAD_START = 12 * 60
SLIP_WINDOW = 90
LEAD_THRESHOLD = 2000
SLIP_DROP = 1500
OBJECTIVE_KINDS = {"baron", "dragon", "elder", "atakhan"}
SLIP_KINDS = ("fight", "caught-objective", "caught", "objective", "map")


def _team_side(game, team):
    team = str(team)
    info = game.get("teams", {}).get(team)
    return info.get("side") if info else None


def _gold_row(game, second):
    rows = game.get("gold", [])
    low = 0
    high = len(rows)
    while low < high:
        middle = (low + high) // 2
        if rows[middle][0] <= second:
            low = middle + 1
        else:
            high = middle
    index = low - 1
    return rows[index] if index >= 0 else None


def lead_at(game, team, t):
    """Return a team's signed gold lead at second ``t``."""
    side = _team_side(game, team)
    row = _gold_row(game, t)
    if side not in {"blue", "red"} or row is None:
        return 0
    blue_gold, red_gold = row[1:3]
    lead = blue_gold - red_gold
    return lead if side == "blue" else -lead


def _team_deaths(game, team, start, end):
    players = game.get("players", {})
    deaths = []
    for event in game.get("events", []):
        if event.get("kind") != "kill" or not start <= event.get("t", -1) <= end:
            continue
        player = players.get(str(event.get("victim")))
        if not player or str(player.get("team")) != str(team):
            continue
        deaths.append(
            {
                "t": event["t"],
                "name": player.get("name"),
                "champion": player.get("champion"),
                "at": event.get("at"),
            }
        )
    return sorted(deaths, key=lambda death: death["t"])


def _taken_events(game, team, start, end):
    taken = []
    elder_events = {
        (event.get("t"), str(event.get("team")))
        for event in game.get("events", [])
        if event.get("kind") == "elder" and start <= event.get("t", -1) <= end
    }
    for event in game.get("events", []):
        event_team = event.get("team")
        if (
            not start <= event.get("t", -1) <= end
            or event_team is None
            or str(event_team) == str(team)
            or str(event_team) not in game.get("teams", {})
        ):
            continue
        if event.get("kind") not in OBJECTIVE_KINDS | {"herald", "tower"}:
            continue
        if event.get("kind") == "dragon" and (event.get("t"), str(event_team)) in elder_events:
            continue
        item = {"t": event["t"], "kind": event["kind"]}
        for key in ("by", "tower"):
            if event.get(key) is not None:
                item[key] = event[key]
        taken.append(item)
    return sorted(taken, key=lambda event: event["t"])


def _slip_kind(deaths, taken):
    death_times = [death["t"] for death in deaths]
    if any(death_times[index + 2] - death_times[index] <= 30 for index in range(len(death_times) - 2)):
        return "fight"
    objectives = [event for event in taken if event["kind"] in OBJECTIVE_KINDS]
    if 1 <= len(deaths) <= 2 and any(event["t"] > deaths[0]["t"] for event in objectives):
        return "caught-objective"
    if deaths:
        return "caught"
    if objectives:
        return "objective"
    return "map"


def _make_slip(game, team, start, lead_before, lead_after):
    end = start + SLIP_WINDOW
    deaths = _team_deaths(game, team, start, end)
    taken = _taken_events(game, team, start, end)
    return {
        "start": start,
        "lead_before": lead_before,
        "lead_after": lead_after,
        "lost": lead_before - lead_after,
        "deaths": deaths,
        "taken": taken,
        "won": game.get("winner") is not None and str(game.get("winner")) == str(team),
        "kind": _slip_kind(deaths, taken),
    }


def find_slips(game, team):
    """Find greedy, non-overlapping 90-second lead-loss windows for a team."""
    length = game.get("length", 0)
    if length < LEAD_START + SLIP_WINDOW:
        return []

    slips = []
    cursor = LEAD_START
    while cursor + SLIP_WINDOW <= length:
        first_start = None
        for start in range(cursor, length - SLIP_WINDOW + 1, 5):
            before = lead_at(game, team, start)
            after = lead_at(game, team, start + SLIP_WINDOW)
            if before >= LEAD_THRESHOLD and before - after >= SLIP_DROP:
                first_start = start
                break
        if first_start is None:
            break

        last_start = min(first_start + 60, length - SLIP_WINDOW)
        candidates = []
        for start in range(first_start, last_start + 1, 5):
            before = lead_at(game, team, start)
            after = lead_at(game, team, start + SLIP_WINDOW)
            drop = before - after
            if before >= LEAD_THRESHOLD and drop >= SLIP_DROP:
                candidates.append((drop, start, before, after))

        drop, start, before, after = max(candidates, key=lambda item: (item[0], -item[1]))
        slips.append(_make_slip(game, team, start, before, after))
        cursor = start + SLIP_WINDOW
    return slips


def _lead_seconds(game, team, start, end):
    if end <= start:
        return 0

    changes = sorted({row[0] for row in game.get("gold", []) if start < row[0] < end})
    elapsed = 0
    cursor = start
    for change in changes:
        if lead_at(game, team, cursor) >= LEAD_THRESHOLD:
            elapsed += change - cursor
        cursor = change
    if lead_at(game, team, cursor) >= LEAD_THRESHOLD:
        elapsed += end - cursor
    return elapsed


def lead_minutes(game, team):
    """Return minutes spent at least 2,000 gold ahead while a slip can start."""
    risk_end = game.get("length", 0) - SLIP_WINDOW
    return _lead_seconds(game, team, LEAD_START, risk_end) / 60


def game_led(game, team):
    """Return whether the team led by at least 2,000 gold for one minute after 12:00."""
    return _lead_seconds(game, team, LEAD_START, game.get("length", 0)) >= 60


def _team_game_summary(entries):
    result = _empty_summary()
    result["games"] = len(entries)
    for game, team in entries:
        minutes = lead_minutes(game, team)
        slips = find_slips(game, team)
        won = game.get("winner") is not None and str(game.get("winner")) == str(team)
        result["lead_minutes"] += minutes
        result["slips"] += len(slips)
        kinds_in_game = set()
        for slip in slips:
            result["kinds"][slip["kind"]] += 1
            result["kind_outcomes"][slip["kind"]]["slips"] += 1
            kinds_in_game.add(slip["kind"])
        for kind in kinds_in_game:
            result["kind_outcomes"][kind]["games"] += 1
            result["kind_outcomes"][kind]["games_lost"] += int(not won)
        if game_led(game, team):
            result["games_led"] += 1
            outcome = "won" if won else "lost"
            if not won:
                result["led_lost"] += 1
            bucket = "0" if len(slips) == 0 else "1" if len(slips) == 1 else "2+"
            result["led_games_by_slips"][outcome][bucket] += 1
    for kind in SLIP_KINDS:
        outcomes = result["kind_outcomes"][kind]
        outcomes["loss_share"] = outcomes["games_lost"] / outcomes["games"] if outcomes["games"] else 0
    if result["lead_minutes"]:
        result["rate"] = result["slips"] * 10 / result["lead_minutes"]
    return result


def _empty_summary():
    return {
        "games": 0,
        "games_led": 0,
        "led_lost": 0,
        "lead_minutes": 0,
        "slips": 0,
        "rate": 0,
        "kinds": {kind: 0 for kind in SLIP_KINDS},
        "kind_outcomes": {
            kind: {"slips": 0, "games": 0, "games_lost": 0, "loss_share": 0}
            for kind in SLIP_KINDS
        },
        "led_games_by_slips": {
            "won": {"0": 0, "1": 0, "2+": 0},
            "lost": {"0": 0, "1": 0, "2+": 0},
        },
    }


def _combine_summaries(summaries):
    result = _empty_summary()
    for summary in summaries:
        for key in ("games", "games_led", "led_lost", "lead_minutes", "slips"):
            result[key] += summary[key]
        for kind in SLIP_KINDS:
            result["kinds"][kind] += summary["kinds"][kind]
            for key in ("slips", "games", "games_lost"):
                result["kind_outcomes"][kind][key] += summary["kind_outcomes"][kind][key]
        for outcome in ("won", "lost"):
            for bucket in ("0", "1", "2+"):
                result["led_games_by_slips"][outcome][bucket] += summary["led_games_by_slips"][outcome][bucket]
    if result["lead_minutes"]:
        result["rate"] = result["slips"] * 10 / result["lead_minutes"]
    for kind in SLIP_KINDS:
        outcomes = result["kind_outcomes"][kind]
        outcomes["loss_share"] = outcomes["games_lost"] / outcomes["games"] if outcomes["games"] else 0
    return result


def team_table(games):
    """Summarize leads, slips, and slip-kind outcomes for every team and the league."""
    grouped = {}
    names = {}
    for game in games:
        for team, info in game.get("teams", {}).items():
            team = str(team)
            grouped.setdefault(team, []).append((game, team))
            names[team] = info.get("name") or team

    summaries = {team: _team_game_summary(team_entries) for team, team_entries in grouped.items()}
    league = _combine_summaries(summaries.values())
    rows = []
    for team in sorted(grouped, key=lambda key: (names[key].casefold(), key)):
        row = {"team": team, "name": names[team], **summaries[team]}
        comparison = (summary for other, summary in summaries.items() if other != team)
        row["league_without_team"] = _combine_summaries(comparison)
        rows.append(row)
    rows.append({"team": "league", "name": "League", **league})
    return rows


def _gold_values(game, second):
    row = _gold_row(game, second)
    if row is None:
        return {team: None for team in game.get("teams", {})}
    blue, red = row[1:3]
    return {
        team: blue if info.get("side") == "blue" else red if info.get("side") == "red" else None
        for team, info in game.get("teams", {}).items()
    }


def _rounded_position(value):
    return None if value is None else int(round(value / 50) * 50)


def _player_position(points, second):
    if not points:
        return {"x": None, "y": None, "alive": None}
    times = [point[0] for point in points]
    index = bisect_right(times, second) - 1
    if index < 0:
        point = points[0]
        x, y, alive = point[2:5]
    else:
        previous = points[index]
        x, y, alive = previous[2:5]
        if index + 1 < len(points):
            following = points[index + 1]
            gap = following[0] - previous[0]
            if 0 < gap <= 20 and second < following[0]:
                fraction = (second - previous[0]) / gap
                x += (following[2] - x) * fraction
                y += (following[3] - y) * fraction
    return {"x": _rounded_position(x), "y": _rounded_position(y), "alive": alive}


def replay(game, slip):
    """Return 3-second frames from 15 seconds before through 10 seconds after a slip."""
    start = slip["start"]
    end = start + SLIP_WINDOW + 10
    return replay_window(game, max(0, start - 15), end)


def replay_window(game, start, end, interval=3):
    """Return frames across an inclusive replay window."""
    frame_times = list(range(max(0, start), end + 1, interval))
    if frame_times and frame_times[-1] != end:
        frame_times.append(end)
    positions = {player: [] for player in game.get("players", {})}
    for row in game.get("pos", []):
        if row[1] in positions:
            positions[row[1]].append(row)
    for points in positions.values():
        points.sort(key=lambda point: point[0])

    frames = []
    events = sorted(
        (event for event in game.get("events", []) if start - 15 <= event.get("t", -1) <= end),
        key=lambda event: event["t"],
    )
    for index, second in enumerate(frame_times):
        next_second = frame_times[index + 1] if index + 1 < len(frame_times) else end + 1
        frame_events = [event for event in events if second <= event["t"] < next_second]
        frames.append(
            {
                "t": second,
                "players": {player: _player_position(points, second) for player, points in positions.items()},
                "gold": _gold_values(game, second),
                "events": frame_events,
            }
        )
    return frames
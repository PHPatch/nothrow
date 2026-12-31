import csv
import json
from datetime import datetime, timedelta, timezone
from itertools import combinations
from pathlib import Path


SEED = 20260403
TEAMS = {
    "team-northgate": ("Northgate", ("Nemi", "Olan", "Vey", "Rullo", "Tavi")),
    "team-harbor-five": ("Harbor Five", ("Halen", "Mirel", "Sova", "Kettu", "Odea")),
    "team-stonefield": ("Stonefield", ("Eren", "Milo", "Seni", "Toma", "Yori")),
    "team-amber-vale": ("Amber Vale", ("Aven", "Bera", "Calo", "Deni", "Elo")),
    "team-pinecrest": ("Pinecrest", ("Fenn", "Garo", "Havi", "Iren", "Jori")),
    "team-westmere": ("Westmere", ("Kalen", "Lira", "Mori", "Nalo", "Oren")),
    "team-silvermere": ("Silvermere", ("Pavo", "Rina", "Seli", "Taro", "Vima")),
    "team-redwood": ("Redwood", ("Ari", "Bram", "Cira", "Daro", "Evi")),
}
CHAMPIONS = ("Aatrox", "Ahri", "Garen", "Jinx", "Thresh", "Lux", "Lee Sin", "Orianna", "Nami", "Senna")
SAMPLE_SLIP_KINDS = ("fight", "caught-objective", "caught", "objective", "map")


def _slip_scenario(series_number, game_number):
    if (series_number + game_number) % 4 == 0:
        return None, False
    kind = SAMPLE_SLIP_KINDS[(series_number + game_number - 1) % len(SAMPLE_SLIP_KINDS)]
    loss_chance = {"fight": 0.5, "caught-objective": 0.45, "caught": 0.28, "objective": 0.38, "map": 0.12}[kind]
    roll = ((series_number * 37 + game_number * 19) % 100) / 100
    return kind, roll < loss_chance


def _event(event_id, event_type, actor=None, target=None, state=None, full=False):
    return {
        "id": event_id,
        "type": event_type,
        "actor": actor or {},
        "action": {},
        "target": target or {},
        "seriesState": state or {},
        "includesFullState": full,
    }


def _gold_lead(series_number, team_a, team_b, minute, game_number=1):
    leading_team = team_a if (series_number + game_number) % 2 == 0 else team_b
    direction = 1 if leading_team == team_a else -1
    kind, lost = _slip_scenario(series_number, game_number)
    if minute < 12:
        lead = minute * 120
    elif minute <= 18:
        lead = 2400 + (minute - 12) * 200
    elif minute == 19:
        lead = 300 if kind else 3600
    elif kind and lost:
        lead = 300 - (minute - 19) * 520
    elif kind:
        lead = 300 + (minute - 19) * 950
    elif minute >= 25:
        lead = 3500 + (minute - 25) * 350
    else:
        lead = 3600 + (minute - 18) * 100
    return direction * lead


def _position(side, player_index, second):
    minute = second // 60
    step = (minute + player_index * 3) % 9
    if side == "blue":
        return 1400 + min(minute, 25) * 160 + player_index * 170 + step * 19, 1700 + min(minute, 25) * 95 + player_index * 210
    return 14600 - min(minute, 25) * 160 - player_index * 170 - step * 19, 14500 - min(minute, 25) * 95 - player_index * 210


def _player_state(team_id, side, index, second, alive_override=True):
    name = TEAMS[team_id][1][index]
    player_id = f"{team_id}-player-{index + 1}"
    position_second = 840 if index == 0 and 840 <= second < 960 else second
    x, y = _position(side, index, position_second)
    alive = alive_override and not (index == 0 and 840 <= second < 960)
    return {
        "id": player_id,
        "name": name,
        "character": {"name": CHAMPIONS[(index + list(TEAMS).index(team_id)) % len(CHAMPIONS)]},
        "position": {"x": x, "y": y},
        "totalMoneyEarned": 950 + second * 5 + index * 75,
        "alive": alive,
    }


def _actor(team_id, index=0):
    return {
        "type": "player",
        "id": f"{team_id}-player-{index + 1}",
        "state": {"name": TEAMS[team_id][1][index], "teamId": team_id},
    }


def _slip_events(series_number, game_number, team_a, team_b, second, game_id):
    kind, _ = _slip_scenario(series_number, game_number)
    if kind is None:
        return []
    leading_team = team_a if (series_number + game_number) % 2 == 0 else team_b
    trailing_team = team_b if leading_team == team_a else team_a
    leading_side = "blue" if leading_team == team_a else "red"
    events = []
    if second == 1080 and kind in {"fight", "caught-objective", "caught"}:
        deaths = 3 if kind == "fight" else 1
        for index in range(deaths):
            victim_state = _player_state(leading_team, leading_side, index, second)
            victim_state["game"] = {"position": victim_state["position"]}
            events.append(
                _event(
                    f"{game_id}-slip-kill-{index + 1}",
                    "player-killed-player",
                    _actor(trailing_team, index),
                    {"type": "player", "id": f"{leading_team}-player-{index + 1}", "state": victim_state},
                )
            )
    if second == 1140:
        if kind == "caught-objective":
            events.append(_event(f"{game_id}-slip-dragon", "player-completed-slayDragon", _actor(trailing_team, 2)))
        elif kind == "objective":
            events.append(_event(f"{game_id}-slip-baron", "player-completed-slayBaron", _actor(trailing_team, 0)))
        elif kind == "map":
            lost_side = "blue" if leading_side == "blue" else "red"
            events.append(
                _event(
                    f"{game_id}-slip-tower",
                    "player-destroyed-tower",
                    _actor(trailing_team, 3),
                    {"type": "tower", "id": f"{lost_side}-turret-top-2"},
                )
            )
    return events


def _extra_events(series_number, game_number, team_a, team_b, second, game_id):
    minute = second // 60
    episode_mode = (series_number + game_number) % 3
    episode_enabled = (series_number + game_number) % 16 == 0
    current_lead = _gold_lead(series_number, team_a, team_b, 24, game_number)
    leading_team = team_a if current_lead >= 0 else team_b
    trailing_team = team_b if leading_team == team_a else team_a
    leading_side = "blue" if leading_team == team_a else "red"
    trailing_side = "red" if leading_team == team_a else "blue"
    events = []
    if second == 840:
        victim_team = team_b
        victim_state = _player_state(victim_team, "red", 0, second)
        victim_state["game"] = {"position": victim_state["position"]}
        events.append(
            _event(
                f"{game_id}-kill",
                "player-killed-player",
                _actor(team_a, 1),
                {"type": "player", "id": f"{victim_team}-player-1", "state": victim_state},
            )
        )
    if second == 960:
        events.append(
            _event(
                f"{game_id}-respawn",
                "game-respawned-player",
                target={"type": "player", "id": f"{team_b}-player-1", "state": {"name": TEAMS[team_b][1][0], "teamId": team_b}},
            )
        )

    if second == 1500 and episode_enabled:
        victim_state = _player_state(leading_team, leading_side, 0, second)
        victim_state["game"] = {"position": victim_state["position"]}
        events.append(
            _event(
                f"{game_id}-episode-first-death",
                "player-killed-player",
                _actor(trailing_team, 0),
                {"type": "player", "id": f"{leading_team}-player-1", "state": victim_state},
            )
        )
    if second == 1519 and episode_enabled and episode_mode in {0, 1}:
        victim_team = leading_team if episode_mode == 0 else trailing_team
        victim_side = leading_side if episode_mode == 0 else trailing_side
        victim_index = 1 if episode_mode == 0 else 0
        victim_state = _player_state(victim_team, victim_side, victim_index, second)
        victim_state["game"] = {"position": victim_state["position"]}
        events.append(
            _event(
                f"{game_id}-episode-second-death-{episode_mode}",
                "player-killed-player",
                _actor(trailing_team if episode_mode == 0 else leading_team, 1),
                {"type": "player", "id": f"{victim_team}-player-{victim_index + 1}", "state": victim_state},
            )
        )
    if second == 1560 and episode_enabled and episode_mode in {0, 1}:
        baron_taker = trailing_team if episode_mode == 0 else leading_team
        events.append(_event(f"{game_id}-episode-baron", "player-completed-slayBaron", _actor(baron_taker, 0)))

    taker = team_a if minute % 2 == 0 else team_b
    other = team_b if taker == team_a else team_a
    if second == 480:
        events.append(_event(f"{game_id}-dragon", "player-completed-slayDragon", _actor(taker, 2)))
        events.append(_event(f"{game_id}-dragon-kind", "player-completed-slayCloudDrake", _actor(taker, 2)))
    if second == 720:
        lost_side = "red" if taker == team_a else "blue"
        events.append(
            _event(
                f"{game_id}-tower",
                "player-destroyed-tower",
                _actor(taker, 3),
                {"type": "tower", "id": f"{lost_side}-turret-top-1"},
            )
        )
    if second == 1620 and (episode_mode == 2 or not episode_enabled):
        leading_team = team_a if (series_number + game_number) % 2 == 0 else team_b
        mode = (series_number + game_number) % 3
        trailing_team = team_b if leading_team == team_a else team_a
        baron_taker = trailing_team if mode == 1 else leading_team
        events.append(_event(f"{game_id}-baron", "player-completed-slayBaron", _actor(baron_taker, 0)))
    if second == 1680 and series_number % 2 == 0:
        events.append(_event(f"{game_id}-elder", "player-completed-slayElderDragon", _actor(taker, 4)))
    if second == 1500 and series_number % 3 == 0:
        events.append(_event(f"{game_id}-atakhan", "player-completed-slayRuinousAtakhan", _actor(other, 2)))
    events.extend(_slip_events(series_number, game_number, team_a, team_b, second, game_id))
    return events


def _game_events(series_number, game_number, team_a, team_b, duration_minutes, pause):
    game_id = f"sample-game-{series_number:02d}-{game_number}"
    start = datetime(2025, 4, 3, tzinfo=timezone.utc) + timedelta(days=series_number - 1, hours=(game_number - 1) * 3)
    clocks = sorted(set(range(0, duration_minutes * 60 + 1, 60)) | {1519})
    if pause:
        pause_at = 900
        index = clocks.index(pause_at)
        clocks[index + 1:index + 1] = [pause_at, pause_at]

    envelopes = []
    wall_seconds = 0
    for frame_index, second in enumerate(clocks):
        minute = second // 60
        base_gold = 6500 + second * 28
        lead = _gold_lead(series_number, team_a, team_b, minute, game_number)
        leading_team = team_a if (series_number + game_number) % 2 == 0 else team_b
        trailing_team = team_b if leading_team == team_a else team_a
        headcount_mode = (series_number + game_number) % 3
        down_team = leading_team if headcount_mode == 1 else trailing_team if headcount_mode == 2 else None
        blue_gold = base_gold + lead // 2
        red_gold = base_gold - lead // 2
        state_teams = []
        for team_id, side, total_gold in ((team_a, "blue", blue_gold), (team_b, "red", red_gold)):
            state_teams.append(
                {
                    "id": team_id,
                    "name": TEAMS[team_id][0],
                    "side": side,
                    "totalMoneyEarned": total_gold,
                    "players": [
                        _player_state(
                            team_id,
                            side,
                            player_index,
                            second,
                            alive_override=not (team_id == down_team and player_index == 0 and 1500 <= second < 1620),
                        )
                        for player_index in range(5)
                    ],
                }
            )

        game_state = {
            "games": [
                {
                    "id": game_id,
                    "sequenceNumber": game_number,
                    "clock": {"currentSeconds": second},
                    "teams": state_teams,
                }
            ]
        }
        event_list = [
            _event(
                f"{game_id}-state-{frame_index:03d}",
                "series-started-game" if frame_index == 0 else "game-state-updated",
                state=game_state,
                full=True,
            )
        ]
        if frame_index == 0 or second != clocks[frame_index - 1]:
            event_list.extend(_extra_events(series_number, game_number, team_a, team_b, second, game_id))
        envelope = {
            "occurredAt": (start + timedelta(seconds=wall_seconds)).isoformat().replace("+00:00", "Z"),
            "seriesId": f"sample-series-{series_number:02d}",
            "sequenceNumber": frame_index + 1,
            "events": event_list,
        }
        envelopes.append(envelope)
        wall_seconds += 60

    final_minute = duration_minutes
    final_lead = _gold_lead(series_number, team_a, team_b, final_minute, game_number)
    winner = team_a if final_lead >= 0 else team_b
    envelopes.append(
        {
            "occurredAt": (start + timedelta(seconds=wall_seconds)).isoformat().replace("+00:00", "Z"),
            "seriesId": f"sample-series-{series_number:02d}",
            "sequenceNumber": len(envelopes) + 1,
            "events": [_event(f"{game_id}-winner", "team-won-game", {"type": "team", "id": winner}, {"type": "game", "id": game_id})],
        }
    )
    return envelopes


def write_sample(folder):
    """Write the fixed, invented JSONL series feeds used by examples and tests."""
    destination = Path(folder)
    destination.mkdir(parents=True, exist_ok=True)
    pairs = list(combinations(TEAMS, 2))
    assignments = pairs * 2 + [
        ("team-northgate", "team-harbor-five"),
        ("team-stonefield", "team-amber-vale"),
        ("team-pinecrest", "team-westmere"),
        ("team-silvermere", "team-redwood"),
    ]
    series_rows = []

    for series_number, (team_a, team_b) in enumerate(assignments, 1):
        envelopes = []
        for game_number in (1, 2):
            duration = 28
            envelopes.extend(
                _game_events(series_number, game_number, team_a, team_b, duration, pause=series_number == 6 and game_number == 1)
            )
        filename = f"events_sample-{series_number:02d}_grid.jsonl"
        path = destination / filename
        with path.open("w", encoding="utf-8", newline="\n") as output:
            for envelope in envelopes:
                output.write(json.dumps(envelope, sort_keys=True, separators=(",", ":")) + "\n")
        series_rows.append({
            "series_id": f"sample-series-{series_number:02d}",
            "event": "LCS",
            "stage": "Playoffs",
            "scheduled_start": envelopes[0]["occurredAt"],
            "teams": f"{TEAMS[team_a][0]} vs {TEAMS[team_b][0]}",
            "file": filename,
        })

    with (destination / "series.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=("series_id", "event", "stage", "scheduled_start", "teams", "file"))
        writer.writeheader()
        writer.writerows(series_rows)
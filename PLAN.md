# NoThrow: plan

For League of Legends coaches. It finds the moments when a team was ahead and let it slip, replays them, and turns them into practice.

## Words
- **Lead**: how much more gold a team has earned than its opponent.
- **Slip**: after minute 12, a team ahead by 2,000 gold or more loses at least 1,500 of that lead within 90 seconds.
- **At-risk lead time**: minutes a team spent 2,000 or more ahead after minute 12 and at least 90 seconds before game end. Rates are slips per 10 at-risk lead minutes.
- **Baron moment**: every 30 seconds while Baron is up, from 25:00 in 2025 or 20:00 in 2026 and six minutes after each kill, with a 2,000-gold lead and at least 90 seconds left.

## Rules for every page
- Plain words. A coach should get the point in ten seconds.
- Every percentage shows its counts. Small samples say so.
- Say what the data can't show: only what happened, not why.
- Treat this as film review and league-wide lessons, never a forecast of what a team will do next.
- No Riot art, logos or icons. The map is our own drawing.
- Match data is never committed.

## Feed format (one JSON object per line)
Envelope: `{"occurredAt": ISO time, "seriesId": "1", "sequenceNumber": 1, "events": [...]}`.
Event: `{"id", "type", "actor": {"type","id","state"}, "action", "target": {"type","id","state"}, "seriesState", "includesFullState"}`.
- `seriesState.games[]` has `id`, `sequenceNumber` (game number), `clock.currentSeconds`, `teams[]`. Each team has `id`, `name`, `side` ("blue"/"red"), `totalMoneyEarned`, and `players[]` with `id`, `name`, `position {x,y}`, `totalMoneyEarned`, `alive`.
- State is PARTIAL unless `includesFullState` is true: a missing field means unchanged, so keep the last known value. `name` and `side` usually appear only in `series-started-game`. A player's `character.name` (champion) is there too.
- `alive` is false when a player dies and comes back as true in `game-respawned-player` events, whose target state is the player.
- `player-killed-player`: actor.state and target.state have `name`, `teamId` and `game.position`.
- `player-destroyed-tower`, `team-destroyed-tower`: target.id like `blue-turret-bot-1`; the side in the id is the side that LOST it.
- `player-completed-slayBaron`, `-slayDragon`, `-slayElderDragon`, `-slayRuinousAtakhan`, `-slayVoraciousAtakhan`, `-slayThornboundAtakhan`, `-slayRiftHerald`: actor.state.teamId took it. Each dragon also sends a second event such as `-slayCloudDrake`; ignore those.
- `team-won-game`: actor.id won the game in target.id.
- `grid-invalidated-series` and `grid-validated-series`: use the last one seen; skip invalid series.
- Map bounds are x 300 to 16000, y 200 to 16000. Blue base is bottom left, red base top right. y grows upward.
- Baron pit about (4936, 10388). Dragon pit about (9866, 4414).
- Real files are `lol/events_<seriesId>_grid.jsonl.zst`, with `lol/series.csv` (series_id,event,stage,scheduled_start,teams,file).

## What the real matches taught us
- At 5v5, the opponent takes Baron within 90 seconds about 5% of the time; at 4v5, about 16%. The minute-and-lead-adjusted Mantel–Haenszel risk ratio is about 2.8 (95% whole-game bootstrap range 2.1–3.5), with the same direction in both seasons.
- At 5v4, the leader takes Baron about 49% of the time, versus 24% at 5v5. After 30:00, opponent Baron takes are about 11% at 5v5 and 33% at 4v5.
- We could not show that slip kinds carry over to later matches. Their names describe what happened within 90 seconds, not a warning about what will happen next.
- Use these as league-wide coaching lessons and film review, not a team forecast.

## Ideas we dropped
- The first lesson treated catches before an objective as a warning. A strict review found the category depended on the opponent taking an objective afterward, information unavailable at the catch. Rechecking with catch-time information removed the effect, so the lesson was replaced with the forward-looking Baron comparison.

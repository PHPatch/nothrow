# Hold the Lead

Hold the Lead is a browser-based film-review tool for League of Legends teams that spots moments when a gold lead shrank sharply and helps coaches replay them. It summarizes league-wide patterns and offers a fixed Baron practice drill from normalized GRID match feeds. It is for review, not prediction: the results describe things that went together, not proven causes.

## Main lesson

Ahead with Baron up? Count heads first.

With all ten alive, the opponent takes Baron within 90 seconds 5% of the time. With one of yours dead, 16%. Catch one of theirs first and you take it 49% of the time, not 24%. After 30:00, the opponent takes Baron 11% of the time at 5v5 and 33% at 4v5. The minute-and-lead-adjusted Mantel–Haenszel risk ratio is about 2.8 (95% game-resample range 2.1–3.5); the direction also holds by season. The Lessons page shows counts and the lead-slip grid.

## Ideas we dropped

Our first lesson treated catches before an objective as a warning. A strict review found it used hindsight: that category only counted catches followed by the opponent taking the objective, which a coach could not know at the catch. Rechecking with only catch-time information removed the effect, so we replaced it with a forward-looking Baron lesson.

We planned to predict which opponents would throw away leads, tested the idea against match data, and took it out because the results moved too much with the split to support a useful prediction.

## Run the invented sample

Run these three commands from the project directory:

```sh
python -m pip install -r requirements.txt
python -m holdlead.build --sample
python -m http.server 8000 --directory web
```

Open <http://localhost:8000>. The sample is invented and is labelled as such in the app.

## Run on real matches

Use a GRID dataset directory containing the `lol/` event feeds and series metadata. Real match data is not included in this repository. From the project directory:

```sh
python -m holdlead.ingest --data /path/to/grid-dataset
python -m holdlead.build
python -m http.server 8000 --directory web
```

The normalized games are written to `cache/games.jsonl`; the site data is written to `web/data/`. Then open <http://localhost:8000>. To use a different normalized games file or output directory, see `python -m holdlead.build --help`.

## Method

A Baron moment is sampled every 30 seconds while Baron is up: from 25:00 in 2025 games and 20:00 in 2026 games, then again six minutes after each Baron kill. It is included when one team leads by at least 2,000 gold and at least 90 seconds remain. Alive counts come from tracked player state at that second; moments without exactly five tracked players on either side are skipped. The outcome is the first Baron take in the next 90 seconds: opponent, leader, or nobody.

A slip is a 90-second window sampled every 30 seconds after 12:00 in which a team that was at least 2,000 gold ahead lost at least 1,500 gold of its lead. Slip rates divide by at-risk lead minutes only: minutes when a team is at least 2,000 gold ahead, from 12:00 until 90 seconds before the game ends. The Lessons grid groups slip chance by game time and lead size, then shows the share of slipping games lost. Fights can be worth more gold late in the game; that is part of the observed pattern. Slip-kind labels describe what happened during the window, so they cannot be used as a warning.

The Baron comparison is the Mantel–Haenszel common risk ratio for opponent Baron takes at 4v5 versus 5v5, stratified by before 25:00 / 25:00–30:00 / 30:00+ and lead of 2,000–3,999 / 4,000–6,999 / 7,000+. Its 95% range resamples whole games 500 times with a fixed seed. The same summaries are also shown by season.

## Limits

These are observed associations, not evidence that head count caused a Baron take or that a slip caused a loss. Adjustment controls only for game time and lead size; it cannot remove other differences between situations or teams. Match feeds may be incomplete, and results depend on the included matches and definitions. The app is for league-wide film review, not a forecast of what a team will do next.

## Data and authorship

Match data provided by GRID, © GRID eSports GmbH and Riot Games, Inc.; not endorsed by Riot Games, Cloud9, JetBrains or GRID.

JetBrains Junie wrote the code from `docs/junie`.
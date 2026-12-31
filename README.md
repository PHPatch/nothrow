# Hold the Lead

Hold the Lead is a browser-based film-review tool for League of Legends teams that spots moments when a gold lead shrank sharply and helps coaches replay them. It summarizes league-wide slip patterns and builds practice suggestions from normalized GRID match feeds. It is for review, not prediction: the results describe things that went together, not proven causes.

## Main lesson

The gap between catches before an objective and catches elsewhere is partly about when they happened, but the adjusted association is still shown on the Lessons page. Counts and effect estimates: see the Lessons page.

## An idea we dropped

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

A slip is a greedy, non-overlapping 90-second window after 12:00 in which a team that was at least 2,000 gold ahead lost at least 1,500 gold of its lead. Each slip is classified from recorded kills and objectives. The league summaries count each team-game once per slip kind; the Lessons time bands use the slip start and count once per kind and band.

For caught-before-objective versus caught-elsewhere slips, the adjusted comparison is a plain-Python logistic regression of game loss on kind, minute, and gold lead before the slip. Inputs are standardized, and uncertainty is estimated by resampling whole games 1,000 times with a fixed seed; the page reports the odds ratio, bootstrap standard error, and 95% bootstrap range.

## Limits

These are observed associations, not evidence that a catch or slip caused a loss. The adjustment controls only for slip minute and the pre-slip lead; it cannot remove other differences between situations or teams. Match feeds may be incomplete, and results depend on the included matches and the slip definitions. The app is for league-wide film review, not a forecast of what a team will do next.

## Data and authorship

Match data provided by GRID, © GRID eSports GmbH and Riot Games, Inc.; not endorsed by Riot Games, Cloud9, JetBrains or GRID.

JetBrains Junie wrote the code from `docs/junie`.
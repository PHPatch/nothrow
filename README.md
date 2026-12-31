# Hold the Lead

Hold the Lead is a browser film-review tool that helps League of Legends coaches inspect Baron takes and sharp drops in gold leads.

## Finding

Across 1,695 professional matches from GRID in 2025 and 2026, opponents took Baron in 333 of 6,036 sampled moments with all ten players alive (5.5%), and in 65 of 407 moments with one of your players dead (16.0%); when one of theirs was dead, the leader took Baron in 501 of 1,023 moments (49.0%).

The minute-and-lead-adjusted comparison is 2.8 times as often (95% game-resample range 2.2–3.6); these are 30-second moments, so more than one moment can describe the same Baron.

## Five minutes with a coach

1. Pick a team on Lessons and compare the three head-count panels.
2. On Slips, choose **Baron, one down** and open a replay. Pause before Baron is taken and check who is alive.
3. Use the same clip in a team film session; treat it as review of this match, not a forecast.

## What did not hold up

How often teams let leads slip, and the kinds of slip, did not carry over between match halves. Lost leads carried over in part, but most of that link is team strength. The app shows observed matches, not causes or predictions.

## How JetBrains Junie built it

1. Read the match feeds and made an invented sample.
2. Added slip detection, replay pages, team film tools, and the Baron head-count comparison.
3. Fixed the faults that review on the real matches found. The real matches were never given to Junie; review and real-data checks were done outside it.
4. Recorded the prompts, findings, and corrections in [the Junie project history](docs/junie/README.md).

## Run the invented sample

From the project directory:

```sh
python -m pip install -r requirements.txt
python -m holdlead.build --sample
python -m http.server 8000 --directory web
```

Open <http://localhost:8000>; the app labels this data as invented.

## Match-data licence

The repository contains invented sample matches, not licensed GRID match feeds or real match-level output. You need your own GRID access and must follow its data licence; software code is under the MIT licence in [LICENSE](LICENSE).
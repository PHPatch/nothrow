# NoThrow

NoThrow is a browser film-review tool that helps League of Legends coaches inspect Baron takes and sharp drops in gold leads.

## Finding

We looked at 535 cases in 441 professional matches (GRID data, 2025 and 2026) where a leading team lost its first player while Baron was up. When a second player died within 20 seconds, the opponent went on to take Baron in 82 of 209 cases (39%); when nobody else died, 30 of 217 (14%); after a trade, 3 of 109 (3%). You took it in 15 of 209 (7%), 17 of 217 (8%), and 41 of 109 (38%), respectively. Without a second death (the last two cards together) they took it in 33 of 326 cases, 10%. At the same time and lead, a second death goes with losing Baron 3.5 times as often (likely range 2.5 to 5.2). These are links in film, not proof of cause. Groups are fixed 20 seconds after the first death; Barons are counted in the following 60 seconds.

The earlier head-count check found opponent Baron takes in 333 of 6,036 all-alive moments (5.5%) and 65 of 407 moments with one of your players dead (16.0%); leaders took Baron in 501 of 1,023 moments with one opponent dead (49.0%).

## Five minutes with a coach

1. Pick a team on Lessons. Compare the three episode panels and the time/lead table; check the counts under each percentage.
2. On Slips, choose **One down, Baron up**. Watch from 15 seconds before the first death and use the labelled ticks to review the next 20 seconds.
3. In Film session, compare the team's groups with all teams, then try the drill: hold for 20 seconds, trade one back or leave. This is review, not a forecast.

## What could not be shown

We could not show that how often a team slips carries over to later matches. Lost leads carried over in part, but most of that link is team strength. The app shows observed matches, not causes or predictions.

## How JetBrains Junie built it

JetBrains Junie wrote the code of NoThrow, step by step, from written tasks. From step 7 onward, outside reviewers checked the work against real matches, and the faults went back as the next task.

See [How it was built](web/index.html#built) for the stages and the number of written steps and test cases counted from the repository at build time. This sample build lists 27 written steps and 145 automated test cases. The prompts and review notes are in [the Junie project history](docs/junie/README.md).

## Run the invented sample

From the project directory:

```sh
python -m pip install -r requirements.txt
python -m pytest
node --test tests/core.test.mjs
python -m nothrow.build --sample
python -m http.server 8000 --directory web
```

Open <http://localhost:8000>; the app labels this data as invented.

## Match-data licence

The repository contains invented sample matches, not licensed GRID match feeds or real match-level output. You need your own GRID access and must follow its data licence; software code is under the MIT licence in [LICENSE](LICENSE).
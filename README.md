# NoThrow

NoThrow is a browser film-review tool that helps League of Legends coaches inspect Baron takes and sharp drops in gold leads.

- App: <https://nothrow.amplify.app>
- Demo video (2 minutes): <https://youtu.be/TVPMszCzE38>

Made by PHPatch for the Cloud9 x JetBrains "Sky's the Limit" hackathon.

## Finding

We looked at 535 cases in 441 professional matches (GRID data, 2025 and 2026) where a leading team lost its first player while Baron was up. When a second player died within 20 seconds, the opponent went on to take Baron in 82 of 212 cases (39%); when nobody else died, 30 of 210 (14%); after a trade, 3 of 113 (3%). You took it in 16 of 212 (8%), 17 of 210 (8%), and 40 of 113 (35%), respectively. Without a second death (the last two cards together) they took it in 33 of 323 cases, 10%. At the same time and lead, a second death goes with losing Baron 3.3 times as often (likely range 2.4 to 5.1). These are links in film, not proof of cause. Groups are fixed 20 seconds after the first death; Barons are counted in the following 60 seconds.

The earlier head-count check found opponent Baron takes in 333 of 6,036 all-alive moments (5.5%) and 65 of 407 moments with one of your players dead (16.0%); leaders took Baron in 501 of 1,023 moments with one opponent dead (49.0%).

## Five minutes with a coach

1. Pick a team on Lessons. Compare the three episode panels and the time/lead table; check the counts under each percentage.
2. On Slips, choose **One down, Baron up**. Watch from 15 seconds before the first death and use the labelled ticks to review the next 20 seconds.
3. In Film session, compare the team's groups with all teams, then try the drill: hold for 20 seconds, trade one back or leave. This is review, not a forecast.

## What could not be shown

We could not show that how often a team slips carries over to later matches. Lost leads carried over in part, but most of that link is team strength. The app shows observed matches, not causes or predictions.

## How JetBrains Junie built it

JetBrains Junie wrote the code of NoThrow, step by step, from written tasks. From step 7 onward, the work was checked outside Junie on real matches, and the faults went back as the next task.

See [How it was built](web/index.html#built) for the stages and the number of written steps and test cases counted from the repository at build time. The repository has 30 written steps and 152 automated test cases. The prompts and review notes are in [the Junie project history](docs/junie/README.md).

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

## License

Copyright (C) 2026 PHPatch

NoThrow is free software: you can redistribute it and/or modify it under the terms of the GNU Affero General Public License as published by the Free Software Foundation, version 3. It comes without any warranty. See [LICENSE](LICENSE). If you run a changed version as a website, you must offer its users your source code under the same license.

This license covers every version in this repository's history. Early commits carried an MIT license file, but none of them was published under it.

The name NoThrow and the PHPatch name are not part of the license.

## Match data

The repository contains invented sample matches, not GRID match feeds. A few of the Junie task files in `docs/junie` mention the result of a single real game. You need your own GRID access and must follow its data license.

NoThrow isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games, and all associated properties are trademarks or registered trademarks of Riot Games, Inc. Match data provided by GRID. Not affiliated with Cloud9, JetBrains or GRID.

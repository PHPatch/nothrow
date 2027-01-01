# How we built NoThrow with JetBrains Junie

NoThrow is a film-review tool for League of Legends coaches. [Junie](https://www.jetbrains.com/junie/), JetBrains' coding agent, wrote its code in 30 steps on one day, December 31, 2026. We used Junie CLI 26.12.2 with the free Junie Lite model.

## Who did what

- **Junie** wrote the code and its tests, one task at a time, on invented matches it made itself.
- **Claude** wrote the tasks, ran the results on the real matches, opened every page in a real browser, and made a few small corrections by hand. Those are listed in the [project history](docs/junie/README.md).
- **PHPatch** made the calls: what to build, what to cut, and the name.

## The loop

1. **Write one task.** It says what to build, what must stay true, and to start with tests. All 30 are in [docs/junie](docs/junie).
2. **Junie works.** It reads the code, writes the tests, makes the change and runs everything.
3. **Check it outside Junie.** From step 7 on, we ran the result on the real match feeds and compared the counts with a separate script that shares no code with the app.
4. **Send the faults back.** What we found became the next task.

## One step, start to finish

Step 21 broke the main button, and every test still passed. This is from the next fix, [step 23](docs/junie/p23.txt):

> BROKEN: the main button "Watch" on Lessons fails [...] The tests passed because nothing runs app.js. Repair it, and add a check that catches this kind of fault for good.

From Junie's log of that step, shortened:

```
Junie 26.12.2
● Edited files
  Updated web/core.js
● Edited files
  Updated web/app.js
● Edited files
  Updated tests/core.test.mjs
● Edited files
  Updated tests/test_build.py
● node --test tests/core.test.mjs
  All 45 tests passed with no failures.
● python -m pytest
  All 90 Python tests passed.
```

The change is commit [`1fd471d`](https://github.com/PHPatch/nothrow/commit/1fd471d).

## Junie's real screen

These are from [step 30](docs/junie/p30.txt), filmed while Junie worked. The task: read the Proof page's numbers from the data instead of typing them in by hand. It took about three minutes.

1. It wrote the test first, and the test failed.

   ![Junie edits the test file, runs it, and the run is marked red](docs/junie/step-30-1-test-fails.png)

2. It changed the code.

   ![Junie updates core.js, app.js, index.html and a Python test](docs/junie/step-30-2-code-changed.png)

3. It ran everything until it passed.

   ![Junie's log: 98 Python tests passed](docs/junie/step-30-3-all-tests-pass.png)

The change is commit [`3c1af28`](https://github.com/PHPatch/nothrow/commit/3c1af28).

## What went wrong, and what we changed

- **Our first lesson used hindsight.** A catch only counted if the opponent later took an objective, which a coach can't know at the time. We threw the lesson out and built a new one whose groups are fixed before any Baron is counted.
- **Passing tests didn't mean working pages.** Step 21 broke a button and emptied a page, and step 29 stopped every replay. Each time the tests were green. Now a linter reads the page code, and our release check opens every team's pages and plays a replay.
- **Same-second deaths were missed.** After step 29 we found that deaths in the same second as the first weren't counted. Our separate script had the same gap, so the two had agreed with each other. Looking at one replay frame by frame showed it. Nine of 535 cases changed group, and the finding held.

## What we'd tell another team

- Ask for tests first, but look at the page too.
- Keep the real data out of the agent. Invented matches were enough to build on, and they made the edge cases easy to write.
- Write down what was wrong after each step. The next task is mostly that list.
- Two checks that share an assumption are one check.

# Project guidelines

- Start with tests for behavior changes when practical; add a regression test for each confirmed bug and run the complete suite before handing work back.
- Use invented data only in the sample and tests. Never add real match data or claim a result that is not supported by the checked data.
- Use plain words a coach can understand quickly. Show counts with percentages and call out small or missing samples.
- Say what the data shows, not why it happened. Treat the app as film review, not a forecast or causal explanation.
- Look for hindsight: a slip kind can use only facts available at the time it is named, not what happened later in its 90-second window.
- Keep the map, labels and examples original; do not add Riot art, logos or icons.
- Run the full suite with `python -m pytest` and `node --test tests/core.test.mjs`, rebuild the invented sample with `python -m nothrow.build --sample`, and check every page after data, build or UI changes. Do not commit unless the user asks.
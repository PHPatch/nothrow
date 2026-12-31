1. The feed reader threw away a player's first known map position. That made replay dots disappear until the player moved. It now saves the first position and later changes. A feed test checks both.

2. The gold chart joined points across times with no recorded gold, which could draw a made-up trend. The chart now starts a new line after a missing value. A test checks the separate line segments.

3. Replay captions showed only the first event in a moment, and labels such as “Caught Objective” used unclear category names. Captions now include every event and slip kinds use coach-facing words. Tests check both cases.

4. Changing teams quickly could let an older file request replace the newer team's data. Each request now checks that it is still the latest before updating the page. A test checks the request ordering rule.

5. A broken or unknown address could leave the page showing the wrong team or opponent. Routes now resolve to teams that exist and replace the address with a valid one. A test checks an unknown team and opponent.

6. The replay's Space shortcut could stop a focused button or link from working normally. Shortcuts now leave keyboard events from interactive controls alone. Tests cover controls, nested elements, and editable text.

7. Screen readers could not get a useful account of the players shown on the map. The map now has a text description of known player names, teams, and alive or dead state. A test checks the description.

8. The app gave no clear loading status, and a failed team request could leave the previous team's numbers on screen. It now reports loading, marks the page busy, hides old page content, and shows a load error. A shell test checks these states.

9. At 360 pixels the header could crowd its links, and at 768 pixels the two-column overview could squeeze the rate numbers. The header now wraps on small screens and the overview stacks below 900 pixels. A CSS test checks both breakpoint rules.

10. The sample build test compared build output with the same summary function used to produce it, so a shared counting bug could pass. It now also checks the fixed sample's Northgate totals directly: 10 led games, 8 slips, and a rate of 1.0. The sample build test checks the detail file too.
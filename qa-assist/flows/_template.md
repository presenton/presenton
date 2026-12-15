---
id: example
title: What this flow proves, in one line
tags: [smoke]
requires: []
# Optional, for a journey split into parts (one flow per whole journey is the default):
# after: [other-flow-id]   run after these flows; skipped if one of them didn't pass
# restart: before          restart the app first (app.restart, or app.stop + app.start)
# timeout: 25m             this flow's time limit (default: qa.config.json flowTimeout)
---
<!-- Copy this file to flows/<id>.md (or run `qa-assist new <id>`). Write it in plain language:
     the agent turns it into scripts/<id>.k6.js. `requires` lists the .env.qa names the flow needs, as
     your app already names them (e.g. [TEST_EMAIL, TEST_PASSWORD]); without them the flow is skipped,
     not failed.
     One flow = one whole user journey, start to finish: if this flow needs something another flow
     creates (a record, an upload, saved settings), put both in one flow instead of looking for "the
     newest X". Split only when it can't fit one time limit, and then chain the parts with `after`.
     Number the steps, one user action each: step 3 here is step("3. …") in the script and step 3 in
     the report. Name every choice a user makes (a language, a template, a provider) so the script
     makes exactly that one. -->

## Steps
1. Open /some/page
2. Do the thing a user does (click, type, pick "the exact option", upload fixtures/<file>)
3. ...
4. Check the result where the user would (the list, the exported file, after a reload)

## What good looks like
- After step 2: what the screen should show
- The end state: e.g. "an order number is shown and the order appears in /orders"

## Watch for
- Things that have broken before or matter a lot (layout on long names, slow loading, wrong totals)

## Notes for the agent (optional)
- Anything tricky: a modal to close first, a button that appears only after scrolling
- Costly steps (a paid generation, a big upload): which steps create the costly item, so the script can
  reuse it while it's being built (`QA_REUSE_<THING>=<id>`; never in the final recorded run or a QA run)

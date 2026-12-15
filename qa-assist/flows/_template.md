---
id: example
title: What this flow proves, in one line
tags: [smoke]
requires: []
---
<!-- Copy this file to flows/<id>.md (or run `qa-assist new <id>`). Write it in plain language:
     the agent turns it into scripts/<id>.k6.js. `requires` lists the .env.qa names the flow needs, as
     your app already names them (e.g. [TEST_EMAIL, TEST_PASSWORD]); without them the flow is skipped,
     not failed. -->

## Steps
1. Open /some/page
2. Do the thing a user does (click, type, upload fixtures/<file>)
3. ...

## What good looks like
- After step 2: what the screen should show
- The end state: e.g. "an order number is shown and the order appears in /orders"

## Watch for
- Things that have broken before or matter a lot (layout on long names, slow loading, wrong totals)

## Notes for the agent (optional)
- Anything tricky: a modal to close first, a button that appears only after scrolling

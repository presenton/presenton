---
id: language
title: Switching the UI language works, survives a reload, and Arabic switches the layout to right-to-left
tags: [free, i18n]
requires: []
---

## Steps
1. Sign in and open /settings
2. In the language section, pick Deutsch
3. Reload the page
4. Pick العربية (Arabic)
5. Pick English again

## What good looks like
- Step 2: the UI is in German (e.g. "Abmelden" for Sign out); the page language is `de`
- Step 3: still German after the reload
- Step 4: the UI is in Arabic and the whole layout mirrors to right-to-left (sidebar on the right, text right-aligned)
- Step 5: back to English, left-to-right

## Watch for
- Strings left in English inside the German or Arabic UI (mixed languages), raw i18n keys
- In Arabic: clipped or overlapping text, icons pointing the wrong way, controls that stay left-aligned

## Notes for the agent
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).
- Leave the UI in English at the end so other flows aren't affected, even when a step fails.

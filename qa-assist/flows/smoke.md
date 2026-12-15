---
id: smoke
title: A signed-in user can open every main page without errors
tags: [smoke]
requires: [QA_USER, QA_PASSWORD]
---

## Steps
1. Open / and sign in with QA_USER / QA_PASSWORD
2. Open /dashboard
3. Open /upload (start a new presentation)
4. Open /templates
5. Open /settings

## What good looks like
- After sign-in: the app opens (dashboard or the new-presentation page), not the sign-in screen
- Dashboard: the page renders with its sidebar; an empty "no presentations yet" state is fine on a fresh install
- /upload: the prompt box and the slide-count / language controls are visible
- /templates: built-in templates are listed with preview thumbnails
- /settings: provider settings and the preferences (language) section are visible

## Watch for
- Error toasts, blank pages, "undefined" or raw i18n keys (e.g. `settings.signOut`) in the UI
- Broken template thumbnails
- Console errors and failed /api requests on any page

---
id: smoke
title: A signed-in user can open every main page without errors
tags: [free, smoke]
requires: [AUTH_USERNAME, AUTH_PASSWORD]
---

## Steps
1. Open / and sign in
2. Open /dashboard
3. Open /upload (start a new presentation)
4. Open /templates
5. Open /custom-template
6. Open /settings
7. Open /admin

## What good looks like
- After sign-in: the app opens (dashboard or the new-presentation page), not the sign-in screen
- Dashboard: the page renders with its sidebar; an empty "no presentations yet" state is fine on a fresh install
- /upload: the prompt box and the slide-count / language controls are visible
- /templates: built-in templates are listed with preview thumbnails
- /custom-template: "Create a New Template" with the PowerPoint upload area
- /settings: provider settings and the preferences (language) section are visible
- /admin: the user list with the signed-in user in it

## Watch for
- Error toasts, blank pages, "undefined" or raw i18n keys (e.g. `settings.signOut`) in the UI
- Broken template thumbnails
- Console errors and failed /api requests on any page

## Notes for the agent
- Login for every flow: `AUTH_USERNAME` / `AUTH_PASSWORD` from `.env.qa`, the Presenton account the app
  already has. Every flow lists them in `requires`, so without them it skips.

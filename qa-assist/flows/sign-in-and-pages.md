---
id: sign-in-and-pages
title: A wrong password is rejected, the right one signs in, every main page opens without errors, and sign-out locks the app again
tags: [free, smoke, auth]
requires: [AUTH_USERNAME, AUTH_PASSWORD]
---
<!-- Free: no model calls. Replaces the old `auth` and `smoke` flows (one journey: sign in, use the app, sign out). -->

## Steps
1. Open / while signed out
2. Sign in with the QA username and a wrong password
3. Sign in with the QA username and password
4. Open /dashboard
5. Open /upload (start a new presentation)
6. Open /templates
7. Open /custom-template
8. Open /settings
9. Open /admin
10. Go to /settings and click Sign out
11. Open /dashboard directly

## What good looks like
- Step 1: the "Sign in to continue" screen with Username and Password fields
- Step 2: a clear error message; still on the sign-in screen; the password field is not cleared into a weird state
- Step 3: the app opens (dashboard or the new-presentation page), not the sign-in screen
- Step 4: the dashboard renders with its sidebar; an empty "no presentations yet" state is fine on a fresh install
- Step 5: /upload: the prompt box and the slide-count / language controls are visible
- Step 6: /templates: built-in templates are listed with preview thumbnails
- Step 7: /custom-template: "Create a New Template" with the PowerPoint upload area
- Step 8: /settings: provider settings and the preferences (language) section are visible
- Step 9: /admin: the user list with the signed-in user in it
- Step 10: back on the sign-in screen
- Step 11: still the sign-in screen, no app content leaks through

## Watch for
- A wrong password that signs in anyway, or a generic "something went wrong" instead of a credentials error
- Error toasts, blank pages, "undefined" or raw i18n keys (e.g. `settings.signOut`) in the UI
- Broken template thumbnails
- Console errors and failed /api requests on any page
- After sign-out, any page that still shows app data

## Notes for the agent
- Login for every flow: `AUTH_USERNAME` / `AUTH_PASSWORD` from `.env.qa`, the Presenton account the app
  already has. Every flow lists them in `requires`, so without them it skips.
- Steps 4–9 open each page the way a user does once signed in (the sidebar, or typing the URL); with no
  text provider configured every page except /settings bounces to the provider onboarding: fail with
  "no text provider configured" (see NOTES.md).

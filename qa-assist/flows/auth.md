---
id: auth
title: Sign-in rejects a wrong password, accepts the right one, and sign-out locks the app again
tags: [free, smoke, auth]
requires: []
---

## Steps
1. Open / while signed out
2. Sign in with the QA username and a wrong password
3. Sign in with the QA username and password
4. Go to /settings and click Sign out
5. Open /dashboard directly

## What good looks like
- Step 1: the "Sign in to continue" screen with Username and Password fields
- Step 2: a clear error message; still on the sign-in screen; the password field is not cleared into a weird state
- Step 3: the app opens
- Step 4: back on the sign-in screen
- Step 5: still the sign-in screen, no app content leaks through

## Watch for
- A wrong password that signs in anyway, or a generic "something went wrong" instead of a credentials error
- After sign-out, any page that still shows app data

## Notes for the agent
- Login: `AUTH_USERNAME` / `AUTH_PASSWORD`, else `qa-admin` / `qa-assist-local` (see `smoke`).

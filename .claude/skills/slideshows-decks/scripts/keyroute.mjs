// Send the Slideshows API key with a request without letting it follow a redirect elsewhere.
//
// `route.continue({headers})` keeps the overridden headers on every redirect hop, so a 302 from
// the app to an identity provider (SSO, auth proxy) would hand the key to that third party.
// Fetching with maxRedirects: 0 and fulfilling the raw response makes the browser follow the
// redirect itself, and the next hop comes back through the route handler and its origin check.

export async function continueWithKey(route, key) {
  const headers = { ...route.request().headers(), authorization: `Bearer ${key}` };
  const response = await route.fetch({ headers, maxRedirects: 0 });
  return route.fulfill({ response });
}

// Light load smoke on endpoints that never call an LLM or a paid API.
//
//   cd qa-assist && set -a && . ./.env.qa && set +a && k6 run k6/smoke.js
//
// Env: QA_BASE_URL (or QA_PORT), QA_ADMIN_USER, QA_ADMIN_PASSWORD.
// Every request carries a `name` tag and has its own p(95) threshold, so
// `--summary-export` contains one http_req_duration sub-metric per endpoint
// (baselines/k6-baseline.json is built from those).
import http from "k6/http";
import { check, fail, sleep } from "k6";

const BASE = __ENV.QA_BASE_URL || `http://localhost:${__ENV.QA_PORT || "5055"}`;

// name tag -> request path. Tags drop the query string so names stay stable.
const ENDPOINTS = {
  "/api/v1/auth/verify": "/api/v1/auth/verify",
  "/api/v1/ppt/template/all": "/api/v1/ppt/template/all",
  "/api/v1/ppt/presentation/all": "/api/v1/ppt/presentation/all",
  "/api/v1/ppt/icons/search": "/api/v1/ppt/icons/search?query=growth&limit=5",
};

const P95_MS = 1500;

const perEndpoint = {};
for (const name of Object.keys(ENDPOINTS)) {
  perEndpoint[`http_req_duration{name:${name}}`] = [`p(95)<${P95_MS}`];
}

export const options = {
  vus: 10,
  duration: "30s",
  thresholds: {
    http_req_failed: ["rate<0.01"],
    http_req_duration: [`p(95)<${P95_MS}`],
    checks: ["rate>0.99"],
    ...perEndpoint,
  },
};

export function setup() {
  if (!__ENV.QA_ADMIN_USER || !__ENV.QA_ADMIN_PASSWORD) {
    fail("QA_ADMIN_USER and QA_ADMIN_PASSWORD must be set (source qa-assist/.env.qa)");
  }
  const res = http.post(
    `${BASE}/api/v1/auth/login`,
    JSON.stringify({ username: __ENV.QA_ADMIN_USER, password: __ENV.QA_ADMIN_PASSWORD }),
    { headers: { "Content-Type": "application/json" }, tags: { name: "/api/v1/auth/login" } },
  );
  if (!check(res, { "login 200": (r) => r.status === 200 })) {
    fail(`login failed: HTTP ${res.status}`);
  }
  const cookies = {};
  for (const [name, vals] of Object.entries(res.cookies)) cookies[name] = vals[0].value;
  return { cookies };
}

export default function (data) {
  const jar = http.cookieJar();
  for (const [name, value] of Object.entries(data.cookies)) jar.set(BASE, name, value);
  for (const [name, path] of Object.entries(ENDPOINTS)) {
    const res = http.get(`${BASE}${path}`, { tags: { name } });
    check(res, { [`${name} 200`]: (r) => r.status === 200 });
  }
  sleep(1);
}

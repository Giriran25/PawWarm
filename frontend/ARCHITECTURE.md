# PAWWARM frontend system design

## Product experience

The interface combines a public, editorial landing page with an authenticated winter-care workspace. Forest green, warm amber, and off-white connect the two experiences. The overview includes a Lenis-driven 420vh scroll story, with a vector fallback while licensed photo layers are unavailable; reduced-motion users see a static scene at its middle waypoint.

## Application structure

```text
src/
  App.jsx                    Route table and lazy page boundaries
  context/AuthContext.jsx    Authenticated/demo user state
  components/                App shell, navigation, badges, notices and reusable UI
  pages/                     Landing, overview, directory, map, missions, review, QR and auth flows
  services/api.js            HTTP client, API adapter, response normalization and preview data
  services/auth.js           Cognito public-client auth and ID-token session management
  index.css                  Design tokens, responsive layout and motion system
  experience.css             Public story, auth media fallback and scroll-dive styling
```

## Route and access model

- `/report/:token` is a public QR reporting route and does not require a logged-in browser session.
- `/` is the public landing page. `/login`, `/signup`, and `/forgot-password` provide Cognito account flows.
- `/overview` is protected and presents the winter story before the operations dashboard.
- The operational workspace routes are guarded when Cognito environment configuration is present.
- The signup role-intent selector is informational only and is not used to assign a role. The backend remains authoritative for access control; UI role labels and hidden controls are not security boundaries.

## Data flow

Pages call service functions rather than calling Axios directly. `api.js` owns endpoint paths, Cognito ID-token injection, response normalization, demo-mode storage and error formatting. Components use the task object returned by successful mutations instead of guessing its next state. Public health and `/public/...` calls do not attach a Cognito token.

Member 1 community, priority, task, and evidence routes are connected. The complete endpoint matrix and current status are in [`README.md`](./README.md#backend-endpoint-compatibility). Member 3's public QR/report, observation review, score, weather, and scheduled-refresh interfaces are integrated. Scores remain explicitly pending until a timestamped backend result is available.
Community detail loads its private shelter inventory from the owner-only shelter-list endpoint. The existing community QR panel reloads active codes through the owner-only `/communities/{id}/qrs` endpoint, so maintainers can recover them after refresh. Revocation uses the protected `/communities/{id}/qr/revoke` endpoint; the opaque token is sent in the request body and never placed in the revocation URL.

## Security boundaries

- Cognito **ID tokens** are sent as `Authorization: Bearer <id-token>`, as required by the configured HTTP API JWT authorizer.
- Auth initialization refreshes sessions near expiry. The ID token is checked for its token-use, app-client audience, expiry, subject, and configured issuer before the frontend treats it as a signed-in session; API Gateway still performs authoritative JWT verification.
- The public Cognito app client has no client secret. A client secret or IAM credentials must never be added to browser environment variables.
- The frontend currently uses direct Cognito user-pool API calls, not hosted UI redirects, so callback/logout URL registration is not used by this flow. If hosted UI or federation is added, configure exact HTTPS callback and sign-out URLs for each environment and set the matching API CORS origin.
- Public map locations use rounded public coordinates only; private exact coordinates are never derived in the UI.
- Evidence photos are uploaded via a backend-created presigned S3 POST. The browser sends the returned task-scoped object key to task completion; the backend validates key shape and S3 object existence, while task lifecycle ownership/status checks remain enforced by the task operations.
- Anonymous QR observations remain pending until a maintainer verifies them.

## Demo mode and truthfulness

When `VITE_API_URL` is not configured, the browser uses fictional sample communities and tasks only when `VITE_DEMO_MODE=true`, stored locally for interactive preview. Production configuration must set `VITE_DEMO_MODE=false`. The UI labels the preview clearly and does not represent sample data as live reports. It does not fabricate Winter Attention Scores or public aggregate statistics: those remain unavailable until their respective backend feeds exist. `VITE_DEFAULT_CITY` is `Bangalore`, consistent with the SAM `RefreshCities` default.

The current Cognito setup supports password sign-in only. A Google button must remain absent until a hosted UI domain, an enabled Google identity provider, and matching app-client OAuth settings are configured.

## Live integration gate

Before production deployment, validate actual handler schemas for:

1. `GET /priority` response and public-coordinate fields.
2. `GET /tasks` response, including status, ownership visibility and expiry.
3. `POST /uploads/presign` request/response (`url`, `fields`, `key`) and S3 POST constraints.
4. `POST /tasks/{taskId}/complete` evidence key body.
5. Public QR lookup/report response and accepted observation enums.
6. Pending-observation retrieval and maintainer decision endpoint path/body.
7. Cognito app client authentication flow, token refresh and API Gateway JWT authorizer behavior.

The task workspace loads open tasks and the authenticated volunteer's retained assignments from `/tasks/mine`, so active tasks survive browser reloads. Existing assigned records must be backfilled into GSI3 when that index is deployed. Maintainers can view their private shelter list from a community detail route; other maintainers receive a permission error. `RefreshCities` defaults to Bangalore and can be overridden at deployment; `RateLimitSecretArn` is required.

Use a least-privilege deployment identity. Do not deploy using the AWS account root identity.

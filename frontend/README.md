# PAWWARM frontend

Responsive PAWWARM public site and winter-care workspace. Built with React 18, Vite, React Router, Leaflet, Lucide icons, CSS motion, and a pinned Lenis scroll experience.

## Run locally

```powershell
cd frontend
npm ci
Copy-Item .env.example .env.local
# Set VITE_DEMO_MODE=true in .env.local only when you want the fictional preview.
npm run dev
```

Open the Vite URL shown in the terminal (normally `http://localhost:5173`).

## Environment

Set these in `frontend/.env.local` for live integration:

```env
VITE_API_URL=https://YOUR_API_GATEWAY_URL
VITE_DEFAULT_CITY=Bangalore
VITE_COGNITO_REGION=ap-south-1
VITE_COGNITO_USER_POOL_ID=YOUR_USER_POOL_ID
VITE_COGNITO_CLIENT_ID=YOUR_PUBLIC_USER_POOL_CLIENT_ID
VITE_DEMO_MODE=false
```

The frontend sends the Cognito **ID token** as `Authorization: Bearer <id-token>` on protected API requests. The browser app client must not have a client secret. Cognito password auth is used for sign-in, email verification during sign-up, and Cognito's forgot/confirm-password operations for recovery. The ID token is refreshed using the Cognito refresh-token flow shortly before expiry. Tokens are kept in session storage for the current browser tab.
Set `VITE_DEFAULT_CITY` to the city used by the backend's required `/priority` and `/tasks` query parameters. Bangalore is the default in the frontend and scheduled refresh configuration. The browser session token is scoped to the current tab session.
`VITE_COGNITO_USER_POOL_CLIENT_ID` remains supported as a legacy alias for `VITE_COGNITO_CLIENT_ID`; new configuration should use the canonical name. `VITE_DEMO_MODE` is off by default and only enables fictional local data when `VITE_API_URL` is empty. The direct Cognito user-pool flow does not use hosted-UI callback/logout URLs. If hosted UI or federation is enabled later, register the exact staging and production HTTPS callback and sign-out URLs in Cognito. Set SAM's `AmplifyFrontendOrigin` to the exact HTTPS origin for API Gateway CORS.

Never place AWS secret keys, IAM credentials, a Cognito client secret, or other private values in a `VITE_` variable. Vite variables are bundled into browser code.
The signup role selector records onboarding intent only and is not sent as an authorization claim. The current SAM configuration has no hosted UI domain or federated identity provider, so the app does not show a Google sign-in button.

## Main routes

| Route | Purpose |
|---|---|
| `/` | Public PAWWARM landing page |
| `/overview` | Authenticated winter story, then the operational dashboard |
| `/communities` | Community directory and maintainer registration form |
| `/map` | Public-coordinate community map |
| `/tasks` | Claim, start, release and complete volunteer missions |
| `/scan` | Camera QR scanner and manual token entry |
| `/report/:token` | Anonymous public shelter check-in |
| `/verification` | Maintainer pending-observation queue |
| `/login` | Cognito sign-in or local preview entry |
| `/signup` | Cognito registration and email confirmation |
| `/forgot-password` | Cognito password recovery and confirmation |

## Demo mode

When `VITE_API_URL` is empty, fictional sample records are available only when `VITE_DEMO_MODE=true`. Demo submissions do not reach the backend. The Winter Attention Score is not fabricated: when no timestamped score is returned, the dashboard says the score feed is pending. Public aggregate counts are also shown as unavailable until the backend exposes an appropriate public aggregate endpoint.

## Local visual assets

The public/auth illustrations and authenticated scroll scene currently use original inline vector artwork as a clearly labeled fallback. No licensed community-animal video or prepared transparent scene layers were present in the workspace; the required asset list and preparation guidance are in [`public/media/README.md`](./public/media/README.md). No reference-site photos, falcon footage, or monastery assets are used.

## Backend endpoint compatibility

These are the current frontend service calls compared with `docs/api.md` and the checked-in Lambda handlers. Protected requests attach the Cognito ID token; the backend/API Gateway remains authoritative for authorization. The response adapter preserves the backend `{success, data}` envelope and validates expected response objects.

| Frontend feature | Actual endpoint | Method | Authentication | Status |
|---|---|---|---|---|
| Health check | `/health` | GET | Public | Implemented |
| Community directory and map | `/priority?city=...` | GET | Cognito JWT | Implemented; public allow-list and rounded coordinates only; timestamped score fields appear after refresh |
| Community registration | `/communities` | POST | Cognito JWT | Implemented; maintainer ID comes from JWT claims |
| Private community details | `/communities/{communityId}` | GET | Cognito JWT | Implemented; owner-only; no dedicated detail page currently uses it |
| Shelter creation and QR | `/communities/{communityId}/shelters` | POST | Cognito JWT | Implemented; verifies parent ownership |
| Shelter inventory | `/communities/{communityId}/shelters` | GET | Cognito JWT + community owner | Connected to community details; private shelter fields only |
| Existing QR management | `/communities/{communityId}/qrs` | GET | Cognito JWT + community owner | Loads active QR records after page refresh; tokens are never returned by public routes |
| QR revocation | `/communities/{communityId}/qr/revoke` | POST | Cognito JWT + community owner | Connected to the existing QR panel; token is sent in JSON body; repeat requests are safe |
| Community score detail | `/communities/{communityId}/score` | GET | Cognito JWT | Reads the latest stored score and breakdown; the scheduled producer stores it every three hours |
| Open volunteer missions | `/tasks?city=...` | GET | Cognito JWT | Implemented; returns open, unexpired tasks only |
| Claim/start/release/complete/confirm | `/tasks/{taskId}/{action}` | POST | Cognito JWT | Implemented; response task state is used; backend enforces volunteer/maintainer permissions |
| Presigned evidence upload | `/uploads/presign` | POST | Cognito JWT | Implemented; task owner, `IN_PROGRESS`, JPEG and 2 MB constraints |
| S3 form upload | Backend-returned `uploadUrl` | POST | Presigned form fields | Implemented; private bucket; no API bearer token is sent to S3 |
| QR lookup | `/public/qr/{token}` | GET | Public | Implemented; returns safe shelter summary and approximate location only |
| Anonymous QR report | `/public/qr/{token}/reports` | POST | Public | Implemented; validates, rate-limits, and stores pending report |
| Public community listing | `/public/communities?city=...` | GET | Public | Implemented; requires city and returns rounded coordinates |
| Pending observations | `/communities/{communityId}/observations` | GET | Cognito JWT | Implemented; community maintainer only |
| Observation decision | `/observations/{observationId}/decision` | POST | Cognito JWT | Implemented; maintainer-only; verify/reject persists atomically |
| Existing shelter list | `GET /communities/{id}/shelters` | GET | Cognito JWT + community owner | Connected from the community detail page |

Evidence completion sends the exact task-scoped `objectKey` returned by presigning. The handler validates its shape and checks that the S3 object exists before marking completion. A failed completion can retry with the already uploaded key without uploading another copy.

`GET /tasks` lists open tasks. The authenticated volunteer workspace also loads
`GET /tasks/mine` to restore claimed, in-progress, awaiting-confirmation, and
retained completed tasks after reload.

The backend now includes Member 3's experimental score, Open-Meteo forecast,
public QR/report, observation review, and scheduled refresh implementations.
Scores remain unavailable until the scheduled refresh has successfully stored
a timestamped result; the dashboard does not invent a score. Claimed task
recovery uses the authenticated `/tasks/mine` endpoint and GSI3; retained tasks
are available only while their records remain before TTL cleanup.

SAM deployment must supply `RateLimitSecretArn`; `RefreshCities` defaults to
Bangalore. The secret ARN must identify a Secrets Manager secret containing
the rate-limit HMAC salt.
Only the public Lambda retrieves that secret, at runtime. The scheduler runs
once every three hours and has no S3 or Secrets Manager permissions.

For staging deployment and local non-secret environment generation from stack
outputs, follow [`docs/staging-deployment-guide.md`](../docs/staging-deployment-guide.md).

## Build and hosting

```powershell
npm run test
npm run build
npm run preview
```

`amplify.yml` builds `dist` and includes the SPA route rewrite required by React Router. Add the actual Amplify HTTPS origin to API Gateway and S3 CORS before production use.

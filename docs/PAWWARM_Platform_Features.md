# PAWWARM – Platform Overview, Features and System Logic

**Project:** PAWWARM – Cold-Night Monitoring and Response Platform for Community Animals<br>
**Tagline:** *Cold night. Right shelter. Right help.*<br>
**Project status:** Proposed hackathon MVP / under development<br>
**Primary focus:** Help feeders and volunteers identify which community-animal shelters should be checked first on cold nights, understand why, and coordinate an appropriate response.

---

## 1. Project Overview

PAWWARM is a winter-focused monitoring and response platform for community animals, such as street dogs and cats.

Feeders, shelter maintainers and volunteers may know individual animal communities, but information about shelter condition, bedding condition and the time of the last inspection can be scattered across personal observations and group chats. This makes it difficult to decide which shelters need attention first, especially when several locations need help at the same time.

PAWWARM brings these observations into one workflow. Each registered shelter can have a unique QR code. People can scan the code and submit a condition report. Reports are labelled according to their trust status, and maintainers can verify them. The platform combines the latest verified shelter information with an overnight weather forecast to calculate an explainable **Winter Attention Score**. Volunteers can then view priority tasks, claim them and record the work they complete.

**Core question PAWWARM answers:**

> Which community-animal shelters need attention tonight, why do they need attention, and what useful action can a nearby volunteer take?

PAWWARM is a decision-support and coordination tool. It does not diagnose animals or determine whether a location is medically safe.

## 2. Problem Statement

Feeders and volunteers who care for community animals may not have a shared, up-to-date picture of:

- Which shelters have inadequate, damaged or wet protection.
- When each shelter was last physically checked and verified.
- Whether reported conditions are confirmed or still unverified.
- Which locations should be inspected or assisted first during cold weather.
- Whether an assistance task has already been claimed or completed.

As a result, attention may be allocated informally through memory and messaging groups. Shelters that need a check may be overlooked, while volunteers may not know which action is most useful.

## 3. Target Users and Roles

### 3.1 Feeder / Shelter Maintainer

A feeder or maintainer registers an animal community and its shelter, obtains a QR code, reviews incoming observations, verifies or rejects reports, creates assistance requests and confirms task completion.

### 3.2 Passer-by / Neighbour

A passer-by or neighbour scans a shelter QR code and submits a short condition report. The public reporting flow is designed to work without requiring an account. Such reports are initially marked **PENDING** and are not automatically treated as verified inspections.

### 3.3 Volunteer

A volunteer signs in, views priority communities and open tasks, claims an available task, carries it out, and submits completion information or photo evidence when supported.

### 3.4 Administrator / Project Operator

The operator manages the deployed application, monitors technical health and maintains configuration. This is an operational role, not a replacement for community maintainers who verify local observations.

## 4. Main Platform Modules and Features

### 4.1 User Authentication and Role-Aware Access

- Registered maintainers and volunteers sign in through Amazon Cognito.
- Authenticated API requests carry a Cognito JWT.
- A signed-in user can act as a volunteer.
- Maintainer permissions are associated with the community they own or manage.
- Only an authorised maintainer can verify reports for that community or confirm its tasks.
- Public QR reporting is available without a sign-in, subject to rate limiting and validation.

### 4.2 Animal Community Registration

A maintainer can register a community with information such as:

- Community name or descriptive label.
- City or locality.
- Animal species (for example, dog or cat).
- Estimated animal count.
- Approximate and restricted exact location data.
- Maintainer identity.

The backend generates the community identifier and timestamps. Public views use approximate coordinates rather than exposing the exact location.

### 4.3 Shelter Registration and QR Code Generation

A maintainer can register one or more shelters associated with a community.

Each registered shelter receives:

- A unique shelter identifier.
- Shelter type and notes.
- A unique, opaque QR token.
- A QR scan URL.
- Its latest verified condition summary and last verified inspection time.

The QR token is a reference to a shelter record. It should not reveal private coordinates or personal information. A maintainer must be able to deactivate or revoke a QR token if needed.

### 4.4 QR-Based Shelter Condition Reporting

A person scans a shelter's QR code and submits a short report. The report may include:

- Shelter condition: good, fair, damaged or none.
- Bedding condition: dry, wet, damaged or missing.
- Whether animals are present.
- Approximate animal count.
- Reported vulnerabilities, such as young, sick or injured animals.
- Optional notes.
- Optional photo evidence, if the upload feature is included in the MVP.

The report is saved with a server-generated timestamp and a **PENDING** trust status. The reporting flow should be mobile-friendly and quick to complete.

### 4.5 Observation Verification and Trust Tiers

PAWWARM distinguishes an observation being submitted from an observation being verified.

**PENDING** – A report has been received but has not yet been confirmed by an authorised maintainer. It may provide a limited signal to the attention calculation, but it must be visibly labelled as unverified and must not reset the last-verified inspection clock.

**VERIFIED** – An authorised maintainer has confirmed the report, or an eligible authenticated volunteer has submitted an inspection report through a claimed inspection task under the agreed verification rules. A verified observation can update the shelter's verified-condition summary and last-verified timestamp.

**REJECTED** – A maintainer has rejected the report. It is retained as a record but is not treated as a verified condition.

The verification process records who made the decision and when. Updates to the observation and shelter summary should be performed consistently so that the system does not show a report as verified while leaving the shelter summary outdated.

### 4.6 Weather Integration

PAWWARM uses an external weather forecast service, planned as Open-Meteo, to retrieve relevant overnight forecast information for a shelter's approximate weather cell.

The initial scoring inputs include:

- Forecast minimum temperature for the overnight period.
- Overnight precipitation probability.
- Forecast retrieval timestamp.
- Forecast provider/source.

The system should:

- Refresh weather data on a schedule.
- Cache the latest forecast so the dashboard can continue working if the external API is temporarily unavailable.
- Display the forecast's retrieval time.
- Warn when weather data is stale.
- Clearly label forecast/model information as forecast data, not a physical measurement from the shelter location.
- Attribute Open-Meteo where required by its usage terms.

The implemented scheduled refresh interval is every three hours. Communities in
the same 0.1-degree weather cell share one Open-Meteo request.

### 4.7 Winter Attention Score – Main Decision-Support Feature

The **Winter Attention Score** ranks registered communities according to the reported shelter conditions and available overnight weather information.

It is designed to help volunteers decide which shelters to inspect or assist first. It is an experimental, explainable prioritisation heuristic; it is **not a validated veterinary risk model, a medical diagnosis or proof that an animal is safe or in danger**.

#### Score range and classification

The score ranges from 0 to 100:

| Score | Priority | Meaning in PAWWARM |
|---:|---|---|
| 60–100 | HIGH | Prioritise a check or response soon |
| 35–59 | MEDIUM | Monitor and consider a check |
| 0–34 | LOW | Lower current attention priority |

These are product-design thresholds, not veterinary or government thresholds.

#### Score components

| Component | Maximum points | Proposed rule |
|---|---:|---|
| Cold exposure | 30 | `30 × clamp((15 − Tmin) / 15, 0, 1)` where `Tmin` is the overnight forecast minimum in °C |
| Wet-weather flag | 5 | Add 5 when overnight precipitation probability is at least 60%; otherwise 0 |
| Shelter condition | 20 | None: 20; damaged: 14; fair: 6; good: 0 |
| Bedding condition | 20 | Missing: 20; wet: 18; damaged: 10; dry: 0 |
| Verification staleness | 15 | Less than 12 h: 0; 12–24 h: 5; 24–48 h: 10; over 48 h or never verified: 15 |
| Vulnerable animals | 10 | Verified young, sick or injured animals: 10; unverified report: 5; none reported: 0 |
| **Total** | **100** | Sum of the components, subject to the missing-data and confidence rules below |

`clamp(x, 0, 1)` means values below 0 are treated as 0 and values above 1 are treated as 1.

#### Missing or stale information

- Unknown shelter condition is conservatively scored as no shelter (20 points); unknown bedding is scored as missing (20 points). Missing values set `lowConfidence`.
- Missing or stale weather uses the maximum cold-exposure allowance (30 points), gives no wet-weather points without a usable precipitation probability, and sets `lowConfidence`.
- Verification staleness is 0 points below 12 hours, 5 at 12–24 hours, 10 at 24–48 hours, and 15 above 48 hours or when there is no verified observation.
- Weather older than six hours is treated as stale by the score calculator. The most recent cached forecast can be used, but its age and confidence must remain visible.
- Pending observations never reset the verified-inspection clock. An unverified vulnerability report contributes five of ten vulnerability points and sets `lowConfidence`; other pending fields do not affect the score.
- These are implemented heuristic rules, not validated veterinary risk thresholds. The interface must show when missing or stale inputs affect the result.

#### Example calculation

Example community:

- Overnight minimum forecast: 3°C.
- Rain probability: 20%.
- Shelter condition: fair.
- Bedding condition: wet.
- Last verified inspection: 30 hours ago.
- Young animals: verified as present.

| Component | Points |
|---|---:|
| Cold exposure | 24 |
| Wet weather | 0 |
| Shelter condition | 6 |
| Bedding condition | 18 |
| Verification staleness | 10 |
| Vulnerable animals | 10 |
| **Total** | **68 / 100 – HIGH** |

The dashboard explains the result with reasons such as:

- Cold weather is forecast.
- Bedding was last reported wet.
- The last verified inspection was 30 hours ago.
- Young animals have been verified in the community.

Suggested action: **Inspect the shelter and assess whether dry bedding or other assistance is needed.**

The score prioritises a human check; it does not independently prescribe veterinary treatment or prove the shelter is unsafe.

### 4.8 Priority Dashboard

The dashboard presents animal communities in priority order and allows authorised users to understand the basis for each result.

A priority card can display:

- Community name and approximate location.
- Animal species and estimated count.
- Winter Attention Score.
- HIGH, MEDIUM or LOW priority.
- LOW CONFIDENCE or WEATHER STALE warnings where applicable.
- Last verified inspection time.
- Shelter and bedding condition.
- Short explanations for the score.
- Open assistance or inspection tasks.

A list-based dashboard is an acceptable MVP fallback if a map takes too long to implement.

### 4.9 Assistance Requests with Expiry

A maintainer can create a request for a specific need, for example:

- Dry bedding required.
- Shelter repair required.
- Shelter inspection required.
- Volunteer assistance required.

Each request records its creation time, status and expiry time. The backend checks the expiry timestamp when listing or acting on requests. DynamoDB TTL is used only for eventual cleanup; it must not be relied on to hide expired records immediately.

The initial design limits request expiry to between one hour and seven days.

### 4.10 Volunteer Task Management

The platform turns priority findings or assistance needs into actionable tasks.

A volunteer can:

1. View open tasks, filtered by city or approximate distance where supported.
2. Read the task title, reason and expiry.
3. Claim an open task.
4. Start the task.
5. Submit completion information and optional photo evidence.
6. Submit the task for maintainer confirmation.

A maintainer can confirm completion. If the hackathon team has to reduce scope, maintainer confirmation may be omitted and completed tasks can count as confirmed; this must be reflected consistently in the UI and documentation.

#### Task states

`OPEN → CLAIMED → IN_PROGRESS → AWAITING_CONFIRMATION → COMPLETED`

`EXPIRED` is derived from `expiresAt`; it is not stored as a task status.
Releasing an eligible task returns it to `OPEN`; there is no `RELEASED` status.

#### Preventing double claims

Task claiming uses a DynamoDB conditional update. If two volunteers attempt to claim the same task, only one claim should succeed. The other request receives a conflict response (HTTP 409).

The task's open-task GSI attributes are removed when it is claimed, so it no longer appears in the open-task index.

### 4.11 Automatic Inspection Tasks

The scheduled weather-and-scoring process can create an **Inspect shelter tonight** task for a stale, high-priority community.

The task identifier is deterministic for a community and date so that repeated scheduled runs do not create duplicate inspection tasks for the same community on the same day.

### 4.12 Photo Evidence and Private Storage

Where time permits, a volunteer may attach a JPEG photograph as task-completion evidence.

- The application requests a presigned S3 upload URL.
- The browser uploads directly to a private S3 bucket.
- The backend stores the object key as evidence metadata.
- The bucket is not public.
- File type and size are validated; the proposed maximum is 2 MB.
- The app should remove EXIF location metadata from images before upload where possible.

A photo can support a review, but it is not proof that an animal is healthy or that welfare requirements have been met.

### 4.13 Privacy and Security

- Exact animal-community coordinates are restricted to authorised users with a legitimate need.
- Public views use rounded or approximate coordinates.
- QR tokens are random, opaque and revocable.
- Anonymous public reporting is rate limited.
- Store a hashed IP identifier for rate limiting rather than the raw IP address, subject to the project's privacy notice and retention policy.
- Protected endpoints validate Cognito JWTs.
- Maintainer actions check ownership of the relevant community.
- S3 photo storage remains private and uses short-lived presigned URLs.
- Backend functions use IAM execution roles; credentials must not be hardcoded in source code.
- Inputs are validated and free-text notes are length-limited and sanitised.

## 5. End-to-End User Workflow

1. **Maintainer registers:** A feeder signs in and registers an animal community.
2. **Shelter is registered:** The maintainer adds a shelter and generates its QR code.
3. **Condition is reported:** A passer-by scans the QR and submits a shelter/bedding report.
4. **Report enters review:** The observation is saved as PENDING and appears in the maintainer's verification queue.
5. **Report is reviewed:** The maintainer confirms or rejects the report. Only an eligible verified observation updates the last-verified shelter summary.
6. **Weather is refreshed:** A scheduled process retrieves the overnight forecast and stores a timestamped record.
7. **Score is calculated:** PAWWARM calculates the Winter Attention Score and stores its components, reasons, confidence and algorithm version.
8. **Priority is displayed:** The dashboard ranks communities and highlights those needing attention.
9. **Task is created or requested:** A maintainer or scheduled process creates an actionable inspection or assistance task.
10. **Volunteer responds:** A volunteer claims the open task, completes it and submits evidence or completion details.
11. **Completion is confirmed:** The maintainer confirms the task when that step is enabled.

## 6. Planned Technical Architecture

| Layer | Technology / Service | Responsibility |
|---|---|---|
| Frontend | React + Vite (mobile-friendly PWA) | Registration, QR reporting, priority dashboard and volunteer task UI |
| Frontend hosting | AWS Amplify Hosting | Host the web application and support deployment from Git |
| API | Amazon API Gateway HTTP API | Expose public and authenticated REST endpoints; throttle public routes |
| Application logic | AWS Lambda (Python 3.11) | Handle API requests, validation, score storage and scheduled work |
| Database | Amazon DynamoDB | Store communities, shelters, QR tokens, observations, weather, scores, requests and tasks |
| Object storage | Amazon S3 | Store optional photos privately |
| Authentication | Amazon Cognito | Sign-in and JWT-based identity for maintainers and volunteers |
| Scheduling | Amazon EventBridge Scheduler | Trigger periodic weather refresh and score recalculation |
| Monitoring | Amazon CloudWatch | Lambda logs, error monitoring and alarms |
| Weather data | Open-Meteo API | Provide overnight forecast inputs |
| Map (optional) | Leaflet + OpenStreetMap | Display approximate community locations; a list is the fallback |

### DynamoDB key design

The proposed table uses a single-table design with primary keys `PK` and `SK` and two global secondary indexes:

- **GSI1:** Community priority by city (`GSI1PK = CITY#<city>`; `GSI1SK` sorts by priority rank and inverse score).
- **GSI2:** Open tasks and pending observations using distinct partition-key prefixes (`OPENTASK#<city>` and `PENDOBS#<communityId>`).

Every query must use the key structure and index definitions in `infra/template.yaml`. GSI attributes must be present only on records intended to appear in that index.

## 7. Planned API Groups

### Public routes

- `GET /health` – backend health check.
- `GET /public/communities` – public community view with approximate coordinates.
- `GET /public/qr/{token}` – resolve an active QR token to a safe public shelter label.
- `POST /public/qr/{token}/reports` – submit a PENDING shelter observation.

### Authenticated community and observation routes

- `POST /communities` – create a community.
- `GET /communities/{id}` – retrieve a community, subject to access checks.
- `POST /communities/{id}/shelters` – create a shelter and QR token.
- `GET /communities/{id}/shelters` – list shelters for the owning maintainer.
- `GET /communities/{id}/observations` – retrieve the maintainer's observation queue.
- `POST /observations/{id}/decision` – verify or reject an observation.

### Priority and request routes

- `GET /priority` – retrieve ranked communities.
- `GET /communities/{id}/score` – retrieve the score breakdown.
- `POST /communities/{id}/requests` – create an assistance request.

### Volunteer task routes

- `GET /tasks` – list open tasks.
- `GET /tasks/mine` – list the authenticated volunteer's retained assignments.
- `POST /tasks/{id}/claim` – claim a task atomically.
- `POST /tasks/{id}/start` – start a claimed task.
- `POST /tasks/{id}/complete` – submit completion.
- `POST /tasks/{id}/confirm` – maintainer confirms completion.
- `POST /tasks/{id}/release` – release a task where permitted.

### Photo route

- `POST /uploads/presign` – request a presigned S3 upload URL.

All routes must implement the authentication, ownership, validation and response rules defined in `docs/api.md`.

## 8. MVP Scope for the Hackathon

The MVP should prioritise one complete end-to-end flow over a large collection of unfinished features.

### Must-have MVP features

1. Maintainer sign-in.
2. Community and shelter registration.
3. QR code generation.
4. Public QR scan and condition-report submission.
5. PENDING observation queue and maintainer verification.
6. Weather forecast retrieval and visible freshness.
7. Winter Attention Score calculation with explanation and confidence warning.
8. Priority dashboard.
9. Open volunteer task listing and atomic task claiming.
10. Task completion workflow.

### Include if time permits

- Photo evidence uploads to private S3.
- Map view (a priority list remains an acceptable fallback).
- Scheduled inspection-task creation.
- CloudWatch alarms beyond basic logging.
- More complete request management and dashboard analytics.

### Explicitly out of scope for the initial MVP

- Donations, payments or fundraising.
- Social feed or public discussion forum.
- Full NGO marketplace or resource-exchange network.
- Multi-city production rollout.
- Custom machine-learning model training.
- AI image analysis or automatic animal counting.
- Voice transcription.
- Complex route optimisation.
- Push/SMS notifications.

These may be considered future enhancements, but should not delay the core workflow.

## 9. Example Real-World Scenario

A feeder maintains a shelter used by a community of 12 street dogs. A passer-by scans the shelter QR code and reports that the bedding is wet. The report initially appears as PENDING. The maintainer reviews and verifies it.

PAWWARM combines the verified bedding condition, shelter condition, time since the last verified inspection and overnight weather forecast. The community receives a Winter Attention Score of 68/100 and a HIGH priority label, with the reasons shown to the user.

A volunteer sees an inspection or bedding-assistance task, claims it, visits the shelter and records the completed action. The maintainer confirms the task if confirmation is enabled.

The practical value is that the platform turns scattered observations into a transparent priority and a trackable action.

## 10. Limitations and Responsible Use

- The Winter Attention Score is a prototype heuristic designed for prioritisation; it has not been scientifically or veterinary validated.
- The temperature and rain inputs are forecast data, not on-site measurements.
- Forecast resolution and local shelter microclimates may differ; the app must not imply exact shelter-level weather measurement.
- Missing, stale or unverified data must be shown clearly.
- A high score means a shelter should be prioritised for attention; it does not prove that animals are in danger.
- A low score does not guarantee that a shelter is safe.
- Photos and anonymous reports can be inaccurate and require appropriate review.
- Sample or seeded records must be labelled as sample data. The project must not claim real partnerships, user adoption or impact unless verified.
- Public location precision must be limited to reduce the risk of exposing sensitive animal or feeder locations.

## 11. Suggested Demonstration Flow (Under Three Minutes)

| Time | Demonstration |
|---|---|
| 0:00–0:15 | Hook: “Which shelters need help tonight, and why?” |
| 0:15–0:35 | Show a maintainer registering a community/shelter and its QR code |
| 0:35–1:00 | Scan the QR and submit a wet-bedding report; show PENDING status |
| 1:00–1:25 | Verify the report and show the Winter Attention Score and reasons update |
| 1:25–1:55 | Show the priority dashboard and a volunteer claiming a task |
| 1:55–2:20 | Complete the task and show evidence/confirmation if implemented |
| 2:20–2:45 | Show the AWS services involved: Lambda, DynamoDB, EventBridge, S3 and CloudWatch as applicable |
| 2:45–3:00 | State the prototype's limitations honestly and close with the core value |

The demo must show the actual working application and genuine AWS integration. It should be accessible to a viewer who is signed out of YouTube.

## 12. Development Ownership – Three Members

| Member | Main ownership | Key files / work |
|---|---|---|
| Member 1 – Backend and AWS | Infrastructure, database access, authenticated API routes, task persistence and deployment | `infra/template.yaml`, `backend/src/lib/db.py`, `backend/src/lib/tasks.py`, `backend/src/handlers/app_api.py` |
| Member 2 – Frontend | React application, authentication UI, QR interface, dashboards, task UI and Amplify hosting | Entire `frontend/` directory |
| Member 3 – Logic, weather and testing | Weather ingestion, scoring, observation rules, geo utilities, public reporting logic and QA | `backend/src/lib/scoring.py`, `observations.py`, `geo.py`, `ratelimit.py`, `validation.py`, `backend/src/handlers/public_api.py`, `scheduled_refresh.py`, tests and seed script |

Shared contracts should be maintained in `docs/api.md`, `docs/database.md` and `docs/scoring.md`. Members should avoid editing the same file at the same time and coordinate changes to shared interfaces.

## 13. Expected Outcome

PAWWARM aims to provide a clear, auditable workflow that:

- Collects recent shelter-condition observations.
- Distinguishes unverified reports from verified inspections.
- Uses overnight weather forecasts and shelter conditions to prioritise checks.
- Explains why a community has a particular attention priority.
- Helps volunteers claim and complete practical tasks.
- Protects sensitive locations and user information.

The intended outcome is better visibility and coordination for winter shelter checks. Any real-world impact must be measured during actual use; it should not be claimed from a prototype or seeded demonstration data alone.

---

**Document note:** This document describes the intended PAWWARM product and hackathon MVP. A feature should only be described as implemented after it has been coded, integrated, tested and deployed successfully.

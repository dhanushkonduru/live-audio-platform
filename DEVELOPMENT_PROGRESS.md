# Development progress

## Working flow

The current iPhone app supports two roles. A broadcaster signs in and starts a microphone broadcast. An administrator signs in, is assigned a broadcaster, and can listen while that broadcaster is live. The owner confirmed this audio flow worked between the app on a phone and a simulator.

## Phase status

| Area | Status | Notes |
| --- | --- | --- |
| Project setup | Complete | Flutter, Python, Docker, and iOS simulator development are configured. |
| Live audio | Working | LiveKit rooms carry broadcaster audio; assigned administrators can subscribe. |
| iPhone app | Working development build | Flutter login, broadcaster controls, administrator assignment/listening screens, and secure user-token storage are implemented. |
| Backend | Implemented | FastAPI authentication, role and assignment checks, session tracking, audit records, presence endpoint, and LiveKit token creation. |
| Cloud setup | Deployed | API runs on Google Cloud Run, app data is in Cloud SQL PostgreSQL, and audio is carried by LiveKit Cloud. |
| Production release | Not complete | App Store signing/distribution, production security review, resilience, and operational monitoring remain. |

## Cloud layout

- Google Cloud Run hosts the API at `https://relay-audio-api-v4stbo622q-uc.a.run.app`.
- Google Cloud SQL PostgreSQL stores app accounts, assignments, and session state.
- LiveKit Cloud handles live audio and connects devices across networks.
- LiveKit credentials and backend signing secrets are kept in Google Secret Manager.

The local Docker Compose environment is a separate development option. It can run a local LiveKit server or connect the local API to LiveKit Cloud. It is not required for the deployed Cloud Run app.

## Known follow-up work

- Make expired user sessions recover cleanly in the app; current API and LiveKit access tokens expire, so users may need to sign in again.
- Make admin assignment changes take effect for a broadcast already running, or clearly guide the broadcaster to restart it.
- Improve automatic presence refresh, reconnect handling, and audio-device interruption behavior.
- Add deployment monitoring, database backups, rate limiting suitable for multiple API instances, and a production security review.
- Complete signed release packaging and distribution through the owner's Apple Developer account.

## Useful checks

The deployed API readiness endpoint is:

```sh
curl https://relay-audio-api-v4stbo622q-uc.a.run.app/readyz
```

For simulator use, run Flutter from `mobile` with the deployed API URL. Setup steps are in the [root README](README.md); deployment details are in [infra/cloud-run/README.md](infra/cloud-run/README.md).

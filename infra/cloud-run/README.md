# Google Cloud deployment

This guide documents the current cloud layout and the commands used to deploy the API. It assumes you have access to the project in Google Cloud and that billing is enabled.

## Services

- **Cloud Run:** runs the FastAPI service `relay-audio-api` in `us-central1`.
- **Cloud SQL:** PostgreSQL instance `relay-audio-db` stores accounts, assignments, and broadcast sessions.
- **Secret Manager:** holds the database URL, JWT signing secret, and LiveKit API credentials.
- **LiveKit Cloud:** transports audio between broadcaster and administrator devices.

The API endpoint is `https://relay-audio-api-v4stbo622q-uc.a.run.app`. The iPhone app calls this HTTPS endpoint. LiveKit audio travels directly through LiveKit Cloud; it does not pass through the Cloud Run API.

## Prerequisites

Install and authenticate the Google Cloud CLI with an account that has permission to deploy to the project:

```sh
gcloud auth login
gcloud config set project live-audio-platform-dk19
```

The deployment needs Cloud Run, Cloud Build, Artifact Registry, Cloud SQL Admin, and Secret Manager APIs enabled:

```sh
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  artifactregistry.googleapis.com \
  sqladmin.googleapis.com \
  secretmanager.googleapis.com
```

The runtime service account is `relay-audio-runtime@live-audio-platform-dk19.iam.gserviceaccount.com`. It needs Cloud SQL Client and access to the four runtime secrets listed below. The Cloud SQL connection name is `live-audio-platform-dk19:us-central1:relay-audio-db`.

## Runtime secrets

Create these Secret Manager secrets before deploying. Store values through the Google Cloud console or a secure shell prompt; never place secret values in this README, Flutter code, Git, or a command that will be saved in shell history.

- `relay-database-url`: SQLAlchemy PostgreSQL URL using the Cloud SQL Unix socket, for database `live_audio`.
- `relay-jwt-secret`: a unique random value of at least 32 characters.
- `relay-livekit-api-key`: API key from the correct LiveKit Cloud project.
- `relay-livekit-api-secret`: matching API secret from that LiveKit Cloud project.

For example, create a random JWT signing value without printing it in the documentation:

```sh
python3 -c 'import secrets; print(secrets.token_urlsafe(48))'
```

Add the value to Secret Manager using the console or a carefully handled input method. If LiveKit reports an invalid key or token, confirm the key and secret belong to the same LiveKit Cloud project and update the Secret Manager versions. The helper `sync_livekit_secrets.py` can sync values from `infra/.env`; that file is ignored by Git and must not be copied into source control.

## Deploy or update the API

From the repository root:

```sh
gcloud run deploy relay-audio-api \
  --project live-audio-platform-dk19 \
  --source backend \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8000 \
  --service-account relay-audio-runtime@live-audio-platform-dk19.iam.gserviceaccount.com \
  --add-cloudsql-instances live-audio-platform-dk19:us-central1:relay-audio-db \
  --set-env-vars APP_ENV=production,JWT_TTL_MINUTES=720,LIVEKIT_URL=wss://live-audio-platform-sewe9bb8.livekit.cloud \
  --set-secrets DATABASE_URL=relay-database-url:latest,JWT_SECRET=relay-jwt-secret:latest,LIVEKIT_API_KEY=relay-livekit-api-key:latest,LIVEKIT_API_SECRET=relay-livekit-api-secret:latest
```

Cloud Run ingress is public so the mobile app can call the API. Account, assignment, and session endpoints still require the app's signed-in JWT. The API creates scoped, expiring LiveKit room tokens after checking user role and assignment.

After deployment, check the service and readiness endpoint:

```sh
curl https://relay-audio-api-v4stbo622q-uc.a.run.app/readyz
```

The app can be run against the deployed API from the `mobile` directory:

```sh
flutter run -d 'iPhone 17' \
  --dart-define=API_BASE_URL=https://relay-audio-api-v4stbo622q-uc.a.run.app
```

## Local backend with LiveKit Cloud

For temporary development, `infra/docker-compose.cloud.yml` runs the backend and local database on the Mac while using LiveKit Cloud for audio. Keep its credentials in ignored `infra/.env` or another private environment file. A phone on the same Wi-Fi can reach the Mac backend through the Mac's LAN address. This setup depends on the Mac and its network staying available; it is not the deployed Cloud Run path.

## Cost and security

Cloud SQL and Cloud Run may incur charges. Review current Google Cloud usage and shut down resources you no longer need. Keep LiveKit secrets only on the backend in Secret Manager, keep database/JWT secrets private, and avoid putting production credentials into Flutter build flags. The 720-minute JWT setting is a 12-hour development convenience; use a shorter lifetime and add refresh/re-authentication behavior before a broader production rollout.

# Relay Audio

Relay Audio is an iPhone app for sending live microphone audio from a broadcaster to administrators who have been assigned to that broadcaster. The broadcaster starts and stops the stream. An assigned administrator can listen while it is live.

## Screenshots

| Broadcaster streaming | Administrator listening |
| --- | --- |
| ![Broadcaster is live](docs/images/broadcaster-live.jpg) | ![Administrator is listening](docs/images/admin-listening.jpg) |

These screenshots show the two app roles in a successful live listening session.

## How it works

```text
iPhone app ── sign-in, assignments, access tokens ──> FastAPI backend on Google Cloud Run
     │                                                     │
     └──────────── live microphone audio ───────────────> LiveKit Cloud
                                                           ▲
                   administrator audio playback <──────────┘

FastAPI backend ── user accounts, assignments, sessions ──> Cloud SQL (PostgreSQL)
```

- **iPhone app:** Flutter app with broadcaster and administrator screens.
- **FastAPI backend:** authenticates users, enforces assignments, tracks broadcast sessions, and creates short-lived LiveKit access tokens. The app never receives the LiveKit API secret.
- **LiveKit Cloud:** carries the real-time audio between devices, including devices on different networks.
- **Cloud SQL:** stores accounts, broadcaster assignments, session state, and audit records.

The backend and audio service are separate: Google Cloud Run handles the app API, while LiveKit Cloud handles real-time media. See [ARCHITECTURE.md](ARCHITECTURE.md) for the access rules and [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) for current project status.

## Run the app against the deployed cloud backend

The API is deployed at `https://relay-audio-api-v4stbo622q-uc.a.run.app`. From the repository root, start an installed iPhone simulator and run:

```sh
cd mobile
flutter pub get
flutter run -d 'iPhone 17' \
  --dart-define=API_BASE_URL=https://relay-audio-api-v4stbo622q-uc.a.run.app
```

For a physical iPhone, Xcode must have a valid development signing team and provisioning profile. The phone needs internet access; it does not need to be on the Mac's Wi-Fi. This command creates a debug build for development. App Store distribution needs a separate signed release build.

## Run the local development stack

The local Docker setup is optional. It runs PostgreSQL, a local LiveKit server, and the API on your Mac; it is separate from the deployed Cloud Run and LiveKit Cloud services.

1. Start Docker Desktop.
2. Create the ignored local environment file and set unique values for the database password, JWT secret, and local LiveKit secret:

   ```sh
   cp infra/.env.example infra/.env.local
   ```

3. Set `NODE_IP` in `infra/.env.local` to the Mac's LAN address. The helper below shows the usual Wi-Fi address; check your network interface if it prints nothing:

   ```sh
   ipconfig getifaddr en0
   ```

4. Start the services and check readiness:

   ```sh
   docker compose --env-file infra/.env.local -f infra/docker-compose.yml up --build -d
   docker compose --env-file infra/.env.local -f infra/docker-compose.yml ps
   curl http://127.0.0.1:8000/readyz
   ```

   A healthy API returns `{"status":"ok"}`. Interactive API documentation is at `http://127.0.0.1:8000/docs`.

5. Create the first administrator. The command asks for a password without echoing it:

   ```sh
   docker compose --env-file infra/.env.local -f infra/docker-compose.yml exec backend \
     python -m app.bootstrap_admin admin@example.com
   ```

6. Run the app in the simulator against the local API:

   ```sh
   cd mobile
   flutter pub get
   flutter run -d 'iPhone 17' \
     --dart-define=API_BASE_URL=http://127.0.0.1:8000
   ```

Register a broadcaster in the app. Sign in as administrator, assign that broadcaster, then start the broadcast and choose **Listen** on the administrator screen. For a physical iPhone on the same Wi-Fi, use the Mac's LAN IP instead of `127.0.0.1` and configure iOS signing in Xcode.

## Accounts and access

- Broadcasters register from the app. Administrator accounts are created by the project owner using the backend bootstrap command.
- Only assigned administrators receive permission to listen to a broadcaster.
- Broadcasters can publish audio but cannot subscribe to other users. Administrators can subscribe to assigned broadcasters but cannot publish audio.
- Each broadcast uses its own LiveKit room. If an administrator is assigned after a broadcast has started, stop and restart that broadcast so the new assignment is included.
- API sign-in and LiveKit room access tokens expire. Sign in again if the app reports that a token is expired.

## Repository map

```text
backend/             FastAPI API, database models, migrations, and backend checks
infra/               Local Docker setup, environment template, and cloud deployment notes
mobile/              Flutter iPhone application
docs/images/         Screenshots used above
ARCHITECTURE.md      System design and access-control details
DEVELOPMENT_PROGRESS.md  Completed work and remaining project tasks
```

See [infra/cloud-run/README.md](infra/cloud-run/README.md) for cloud deployment and maintenance notes. Never add real passwords, API secrets, or local `.env` files to Git. The root `.gitignore` excludes those files and generated build output while keeping the example environment template and screenshots.

# Architecture

## Goal

Multiple broadcasters send independent microphone tracks. An administrator is authorized by the backend to select one broadcaster and hear only that broadcaster. Broadcasting is explicit and visibly indicated in the mobile app.

## Proposed system

```mermaid
flowchart LR
  A[Flutter broadcaster] -->|HTTPS: login and token request| B[FastAPI]
  C[Flutter listener] -->|HTTPS: login and authorized selection| B
  B --> D[(PostgreSQL)]
  B -->|short-lived LiveKit token| A
  B -->|short-lived listener token and permission check| C
  A -->|WebRTC: publish to broadcaster's room| L[LiveKit SFU]
  C -->|WebRTC: join only selected broadcaster's room| L
  L -->|participant and track events| B
  B -->|WebSocket presence updates| C
  B -. optional distributed presence .-> R[(Redis)]
```

FastAPI owns identity, role checks, broadcaster-to-administrator assignments, and token creation. PostgreSQL stores users, assignments, broadcast/listening sessions, and audit history. LiveKit carries real-time media. Redis is optional until presence is distributed across multiple backend instances.

The LiveKit API secret stays on the backend in the completed application. Flutter receives only a short-lived participant token. The backend authorizes the selected broadcaster, and listener tokens use subscription permissions so the application cannot grant access merely by hiding an unapproved person in the UI.

Each broadcast session has its own LiveKit room. This keeps the administrator's short-lived token scoped to one assigned broadcaster. Switching sources disconnects from the old room and joins the new one in the same app session. The listener can use automatic subscription because the room token is scoped to a single session room and carries subscribe-only grants. The broadcaster also sets LiveKit subscription permissions for its assigned admin identities before publishing the microphone.

## LiveKit terms

- **WebRTC** establishes real-time peer connections with encrypted media and network-path negotiation.
- **SFU** means selective forwarding unit. LiveKit receives published tracks and forwards them to participants that subscribe, without mixing every source into one stream.
- **LiveKit Server** handles signaling, room/participant state, WebRTC transport, and media forwarding.
- **Room** is a named session boundary. It is created when the first participant joins and is removed after participants leave according to room settings.
- **Participant** is one connected identity in a room, such as `broadcaster-17` or `admin-3`.
- **Audio track** is an individual participant's microphone media stream.
- **Publish** means sending a local track to the room. **Subscribe** means requesting a remote track to receive and play it.
- **Selective subscription** means the listener disables automatic subscription and subscribes only to the selected broadcaster's track. When changing selection, the listener unsubscribes from the old track before subscribing to the new one.
- **STUN** helps WebRTC discover a usable network address. **TURN** relays traffic when direct UDP paths fail or are blocked. LiveKit Cloud manages its public connectivity; a self-hosted internet deployment needs public addressing, firewall rules, and TURN planning.

## Media path

1. The broadcaster signs in to FastAPI and requests a broadcast token.
2. FastAPI creates a new session room and issues a short-lived token limited to that room and microphone publishing.
3. Flutter connects to LiveKit, requests microphone permission, and explicitly publishes the microphone track.
4. The listener asks FastAPI to listen to a broadcaster. The backend checks the admin assignment and active session, then issues a short-lived subscribe-only token for that session's room.
5. Flutter connects to that room and receives its audio track. On a switch, it disconnects and asks for a token for the next assigned broadcaster.
6. LiveKit forwards only subscribed tracks. FastAPI records the listening session; a heartbeat expires disconnected broadcasts and the API sends presence changes over WebSockets.

## Room operation examples

These CLI-shaped examples illustrate LiveKit operations; the Flutter app also implements the room lifecycle.

```sh
# Create a per-broadcaster session room explicitly.
lk --legacy-auth room create audio-check

# Connect a broadcaster and publish a local Opus/Ogg file as an audio track.
lk --legacy-auth room join audio-check --identity broadcaster-1 --publish ./sample.ogg

# In this app the listener receives a token for only one assigned broadcaster room.
# If that room contains multiple tracks, connect with autoSubscribe:false and subscribe
# only to the selected RemoteTrackPublication.
lk --legacy-auth room join audio-check --identity admin-1

# Server-side room tokens are the authorization boundary; track subscription is also explicit.
# After looking up a track SID, select only that track.
lk --legacy-auth room update-subscriptions <track-sid> --room audio-check --identity admin-1 --subscribe

# Stop receiving it when switching away.
lk --legacy-auth room update-subscriptions <track-sid> --room audio-check --identity admin-1 --unsubscribe
```

`lk room join` remains connected until the participant disconnects (Ctrl+C in the CLI example). In Flutter, the same lifecycle is implemented by connecting a `Room`, publishing a local microphone track, changing a remote `TrackPublication` subscription, and disconnecting the room. The API secret is used only to mint the participant token on a trusted server; it is not passed to Flutter.

## Development targets

### Local self-hosted server

Docker Compose publishes TCP 7880 for HTTP/signaling, TCP 7881 for WebRTC fallback, and UDP 7882 for WebRTC media. `infra/livekit.yaml` uses the Mac's LAN address supplied through `NODE_IP` and disables external-IP discovery. Local credentials use `LIVEKIT_LOCAL_API_KEY` and `LIVEKIT_LOCAL_API_SECRET`, separate from Cloud credentials. This is for local testing; a private address cannot serve clients on unrelated networks.

### LiveKit Cloud

The Cloud endpoint is the remote server target for cross-network client tests. It uses its own Cloud API credentials and WebSocket URL, distinct from the local Docker server credentials. A green Cloud dashboard indicates service status, but only a real client join and media test confirms the application's connection path.

## Repository state

- `infra/`: initial LiveKit Compose and server configuration.
- `backend/`: FastAPI service, PostgreSQL schema/migration, role-scoped token endpoints, and tests.
- `mobile/`: Flutter iOS app for broadcaster and administrator flows.

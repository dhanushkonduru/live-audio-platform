from datetime import timedelta

from livekit import api

from app.core.config import settings


TOKEN_TTL = timedelta(minutes=10)


def create_participant_token(*, identity: str, name: str, room_name: str, role: str) -> str:
    if not settings.livekit_api_key or not settings.livekit_api_secret:
        raise RuntimeError("LiveKit server credentials are not configured")

    is_broadcaster = role == "broadcaster"
    grants = api.VideoGrants(
        room_join=True,
        room=room_name,
        can_publish=is_broadcaster,
        can_publish_data=False,
        can_subscribe=not is_broadcaster,
        can_publish_sources=["microphone"] if is_broadcaster else [],
    )
    token = api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
    return (
        token.with_identity(identity)
        .with_name(name)
        .with_ttl(TOKEN_TTL)
        .with_grants(grants)
        .to_jwt()
    )


async def delete_room(room_name: str) -> None:
    client = api.LiveKitAPI(
        url=settings.livekit_api_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )
    try:
        await client.room.delete_room(api.DeleteRoomRequest(room=room_name))
    finally:
        await client.aclose()

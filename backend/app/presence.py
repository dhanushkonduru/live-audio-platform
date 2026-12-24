from __future__ import annotations

from fastapi import WebSocket


class PresenceHub:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        self._connections.discard(websocket)

    async def publish(self, event: dict[str, str]) -> None:
        stale: list[WebSocket] = []
        for socket in tuple(self._connections):
            try:
                await socket.send_json(event)
            except Exception:
                stale.append(socket)
        for socket in stale:
            self.disconnect(socket)


presence_hub = PresenceHub()

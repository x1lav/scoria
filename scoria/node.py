import logging
from typing import Any, AsyncIterator, Dict, List, Optional

import aiohttp
import orjson

from .exceptions import ScoriaConnectionError, ScoriaTrackLoadError
from .track import QueueItem, Track, TrackSource

logger = logging.getLogger(__name__)


class Node:
    def __init__(
        self,
        host: str,
        http_port: int = 9000,
        audio_port: int = 9001,
        token: str = "changeme",
        identifier: Optional[str] = None,
    ) -> None:
        self.host = host
        self.http_port = http_port
        self.audio_port = audio_port
        self.token = token
        self.identifier = identifier or f"{host}:{http_port}"
        self._http_url = f"http://{host}:{http_port}"
        self._ws_url = f"ws://{host}:{http_port}"
        self._session: Optional[aiohttp.ClientSession] = None

    async def connect(self) -> None:
        if self._session and not self._session.closed:
            return
        self._session = aiohttp.ClientSession()
        logger.info("Node connected: %s", self.identifier)

    async def close(self) -> None:
        if not self._session:
            return
        await self._session.close()
        self._session = None
        logger.info("Node closed: %s", self.identifier)

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if not self._session or self._session.closed:
            await self.connect()
        return self._session

    async def _request(
        self,
        method: str,
        path: str,
        json: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        session = await self._ensure_session()
        url = f"{self._http_url}{path}"
        try:
            async with session.request(method, url, json=json) as resp:
                resp.raise_for_status()
                return await resp.json(loads=orjson.loads)
        except aiohttp.ClientError as e:
            raise ScoriaConnectionError(f"Request failed: {e}") from e

    async def resolve(
        self,
        guild_id: int,
        query: str,
        source: TrackSource = TrackSource.YOUTUBE,
    ) -> List[Track]:
        data = {"query": query, "source": source.value}
        resp = await self._request("POST", f"/sessions/{guild_id}/queue/resolve", json=data)
        raw_tracks = resp.get("tracks", [])
        if not raw_tracks:
            return []
        return [Track.from_dict(t) for t in raw_tracks]

    async def enqueue_query(
        self,
        guild_id: int,
        query: str,
        user_id: int,
        position: Optional[int] = None,
        source: TrackSource = TrackSource.YOUTUBE,
    ) -> Dict[str, Any]:
        data = {
            "query": query,
            "user_id": user_id,
            "source": source.value,
        }
        if position is not None:
            data["position"] = position
        return await self._request("POST", f"/sessions/{guild_id}/queue/enqueue", json=data)

    async def get_state(self, guild_id: int) -> Dict[str, Any]:
        return await self._request("GET", f"/sessions/{guild_id}/state")

    async def apply_action(
        self,
        guild_id: int,
        action_type: str,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        data = {"type": action_type, **kwargs}
        return await self._request("POST", f"/sessions/{guild_id}/actions", json=data)

    async def get_nodes(self) -> List[Dict[str, Any]]:
        resp = await self._request("GET", "/nodes")
        return resp.get("nodes", [])

    async def subscribe_ws(self, guild_id: int) -> aiohttp.ClientWebSocketResponse:
        session = await self._ensure_session()
        url = f"{self._ws_url}/sessions/{guild_id}/ws"
        return await session.ws_connect(url)

    async def iter_ws(self, guild_id: int) -> AsyncIterator[Dict[str, Any]]:
        ws = await self.subscribe_ws(guild_id)
        try:
            async for msg in ws:
                if msg.type == aiohttp.WSMsgType.TEXT:
                    yield orjson.loads(msg.data)
                elif msg.type in (aiohttp.WSMsgType.CLOSED, aiohttp.WSMsgType.ERROR):
                    break
        finally:
            if not ws.closed:
                await ws.close()

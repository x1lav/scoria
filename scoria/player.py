import asyncio
import logging
from typing import Any, Dict, List, Optional

import discord

from .events import QueueEndEvent, TrackEndEvent, TrackStartEvent
from .exceptions import ScoriaEnqueueFailed, ScoriaNoNode, ScoriaNotConnected
from .node import Node
from .queue import Queue
from .sink import PCMSink
from .track import QueueItem, Track, TrackSource

logger = logging.getLogger(__name__)


class Player:
    def __init__(self, bot: discord.Client, guild_id: int, node: Node) -> None:
        self.bot = bot
        self.guild_id = guild_id
        self.node = node
        self.queue = Queue()
        self.current: Optional[Track] = None
        self.is_paused: bool = False
        self.is_playing: bool = False
        self.is_connected: bool = False
        self.is_finished: bool = False
        self.volume: int = 100
        self.position_ms: int = 0
        self._voice_client: Optional[discord.VoiceClient] = None
        self._sink: Optional[PCMSink] = None
        self._ws_task: Optional[asyncio.Task] = None
        self._prev_state: Optional[Dict[str, Any]] = None

    async def connect(self, channel: discord.VoiceChannel) -> None:
        if self.is_connected:
            return

        self._voice_client = await channel.connect()

        self._sink = PCMSink(
            host=self.node.host,
            audio_port=self.node.audio_port,
            token=self.node.token,
            guild_id=self.guild_id,
        )
        self._sink.start()
        self._voice_client.play(self._sink)

        self._ws_task = asyncio.create_task(self._ws_listener())
        self.is_connected = True
        logger.info("Player connected guild=%d channel=%s", self.guild_id, channel.id)

    async def disconnect(self) -> None:
        if not self.is_connected:
            return

        if self._ws_task:
            self._ws_task.cancel()
            self._ws_task = None

        if self._sink:
            self._sink.stop()
            self._sink = None

        if self._voice_client and self._voice_client.is_connected():
            await self._voice_client.disconnect()
        self._voice_client = None

        self.is_connected = False
        self.is_playing = False
        self.current = None
        logger.info("Player disconnected guild=%d", self.guild_id)

    async def search(
        self,
        query: str,
        source: TrackSource = TrackSource.YOUTUBE,
    ) -> List[Track]:
        if not self.node:
            raise ScoriaNoNode("No node assigned")
        return await self.node.resolve(self.guild_id, query, source)

    async def play(
        self,
        track: Track,
        user_id: int = 0,
        source: Optional[TrackSource] = None,
    ) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        if not self.node:
            raise ScoriaNoNode("No node assigned")

        query = track.original_url or track.url
        src = source or track.source

        resp = await self.node.enqueue_query(
            self.guild_id,
            query=query,
            user_id=user_id,
            source=src,
        )
        if not resp.get("success"):
            raise ScoriaEnqueueFailed(resp.get("message", "Unknown error"))

        was_finished = self.is_finished

        state = resp.get("state")
        if state:
            self._update_from_state(state)

        await self.node.apply_action(self.guild_id, "play")

        if was_finished and self._sink:
            self._sink.reconnect()
            self.is_finished = False

    async def enqueue(
        self,
        query: str,
        user_id: int = 0,
        position: Optional[int] = None,
        source: TrackSource = TrackSource.YOUTUBE,
    ) -> Dict[str, Any]:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        if not self.node:
            raise ScoriaNoNode("No node assigned")

        resp = await self.node.enqueue_query(
            self.guild_id,
            query=query,
            user_id=user_id,
            position=position,
            source=source,
        )
        if not resp.get("success"):
            raise ScoriaEnqueueFailed(resp.get("message", "Unknown error"))

        was_finished = self.is_finished

        state = resp.get("state")
        if state:
            self._update_from_state(state)

        if was_finished and self._sink:
            self._sink.reconnect()
            self.is_finished = False

        return resp

    async def pause(self) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        await self.node.apply_action(self.guild_id, "pause")

    async def resume(self) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        await self.node.apply_action(self.guild_id, "resume")

    async def skip(self) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        await self.node.apply_action(self.guild_id, "skip")

    async def stop(self) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        await self.node.apply_action(self.guild_id, "stop")

    async def clear_queue(self) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        await self.node.apply_action(self.guild_id, "clear")

    async def set_volume(self, volume: int) -> None:
        if not self.is_connected:
            raise ScoriaNotConnected("Player is not connected")
        await self.node.apply_action(self.guild_id, "set_volume", volume=volume)

    def _update_from_state(self, state: Dict[str, Any]) -> None:
        raw_current = state.get("current")
        self.current = Track.from_dict(raw_current) if raw_current else None
        self.is_paused = state.get("paused", False)
        self.is_playing = bool(self.current and not self.is_paused)
        self.volume = state.get("volume", 100)
        self.position_ms = state.get("position_ms", 0)
        self.is_finished = state.get("is_finished", False)
        self.queue._sync(state.get("queue", []))

    def _dispatch_state_diff(self, prev: Optional[Dict[str, Any]], new: Dict[str, Any]) -> None:
        prev_current = (prev or {}).get("current") or {}
        prev_current_id = prev_current.get("id") if isinstance(prev_current, dict) else None
        new_current = new.get("current") or {}
        new_current_id = new_current.get("id") if isinstance(new_current, dict) else None
        prev_finished = (prev or {}).get("is_finished", False)
        new_finished = new.get("is_finished", False)

        if prev_current_id and prev_current_id != new_current_id:
            old_track = Track.from_dict(prev_current)
            if old_track:
                TrackEndEvent(self, old_track).dispatch(self.bot)

        if new_current_id and new_current_id != prev_current_id:
            new_track = Track.from_dict(new_current)
            if new_track:
                TrackStartEvent(self, new_track).dispatch(self.bot)

            if self.is_finished and self._sink:
                self._sink.reconnect()
                self.is_finished = False

        if new_finished and not prev_finished:
            QueueEndEvent(self).dispatch(self.bot)

    async def _ws_listener(self) -> None:
        while self.is_connected:
            try:
                async for state in self.node.iter_ws(self.guild_id):
                    if not state or not isinstance(state, dict):
                        continue
                    if "error" in state:
                        logger.warning("WS error guild=%d: %s", self.guild_id, state["error"])
                        continue
                    self._dispatch_state_diff(self._prev_state, state)
                    self._update_from_state(state)
                    self._prev_state = state
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.error("WS listener error guild=%d: %s", self.guild_id, e)

            if not self.is_connected:
                return
            await asyncio.sleep(2)

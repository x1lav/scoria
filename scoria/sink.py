import asyncio
import json
import logging
import queue
import threading
from typing import Optional

from discord import AudioSource

logger = logging.getLogger(__name__)

FRAME_SIZE = 3840
SILENCE = b"\x00" * FRAME_SIZE


class PCMSink(AudioSource):
    def __init__(self, host: str, audio_port: int, token: str, guild_id: int) -> None:
        self._host = host
        self._audio_port = audio_port
        self._token = token
        self._guild_id = guild_id
        self._buffer: queue.Queue[bytes] = queue.Queue(maxsize=50)
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._reconnect_event: Optional[asyncio.Event] = None
        self._connected = False

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def _run_loop(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._reconnect_event = asyncio.Event()
        self._reconnect_event.set()
        try:
            self._loop.run_until_complete(self._pump())
        except Exception as e:
            logger.error("PCMSink pump fatal error guild=%d: %s", self._guild_id, e)
        finally:
            self._loop.close()

    async def _pump(self) -> None:
        while self._running:
            await self._reconnect_event.wait()
            if not self._running:
                break

            try:
                await self._stream_session()
            except Exception as e:
                logger.warning("PCMSink stream error guild=%d: %s", self._guild_id, e)

            if not self._running:
                break

            self._connected = False
            self._reconnect_event.clear()
            logger.info("PCMSink waiting for reconnect signal guild=%d", self._guild_id)

    async def _stream_session(self) -> None:
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self._host, self._audio_port),
            timeout=10.0,
        )

        handshake = json.dumps({"token": self._token, "guild_id": self._guild_id})
        writer.write((handshake + "\n").encode())
        await writer.drain()

        self._connected = True
        logger.info("PCMSink TCP connected guild=%d", self._guild_id)

        try:
            while self._running:
                try:
                    data = await asyncio.wait_for(
                        reader.readexactly(FRAME_SIZE),
                        timeout=1.0,
                    )
                    self._buffer.put(data, timeout=0.5)
                except asyncio.TimeoutError:
                    continue
                except asyncio.IncompleteReadError:
                    logger.info("PCMSink EOF guild=%d", self._guild_id)
                    break
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    def reconnect(self) -> None:
        if not self._running or not self._loop or not self._reconnect_event:
            return
        self._loop.call_soon_threadsafe(self._reconnect_event.set)
        logger.info("PCMSink reconnect triggered guild=%d", self._guild_id)

    def read(self) -> bytes:
        if not self._running:
            return b""
        try:
            return self._buffer.get(timeout=0.02)
        except queue.Empty:
            return SILENCE

    def is_opus(self) -> bool:
        return False

    def stop(self) -> None:
        self._running = False
        if self._loop and self._reconnect_event:
            self._loop.call_soon_threadsafe(self._reconnect_event.set)
        self._buffer.put(b"", block=False)

    def cleanup(self) -> None:
        self.stop()

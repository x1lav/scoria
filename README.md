# Scoria

Scoria is an asynchronous Python wrapper for AstraLink, inspired by [Pomice](https://github.com/cloudwithax/pomice). It provides a high-level interface for managing music playback in Discord bots, including node management, track loading, queue handling, and playback controls.

AstraLink is a custom music backend (similar to Lavalink), with HTTP APIs for control, WebSocket for real-time updates, and TCP for audio streaming (raw PCM frames). Scoria handles the control aspects via HTTP/WS and provides utilities for audio integration with discord.py.

## Features
- **Node Management**: Auto-discovery of multiple AstraLink nodes via Redis, load balancing, and failover.
- **Player Management**: Per-guild players with queue, playback controls (play, pause, skip, stop, volume).
- **Track Loading**: Resolve queries/URLs from YouTube, Spotify, SoundCloud (mirrors AstraLink's sources).
- **Real-time Updates**: WebSocket subscriptions for state changes (e.g., new track, queue end).
- **Discord.py Integration**: Custom `PCMSink` for receiving PCM from AstraLink's TCP stream and encoding to Opus in Python (no FFmpeg required; uses `opuslib`).
- **Error Handling**: Retries on node failures, automatic re-assignment on errors.
- **Asyncio-Native**: Full async support.

## Installation
Install with uv (recommended) or pip:

```bash
# With uv (fast Python package manager)
uv add scoria

# Or with pip
pip install scoria
```

**System Dependencies**: For Opus encoding, install `libopus` (e.g., `apt install libopus-dev` on Ubuntu, `brew install opus` on macOS). `opuslib` binds to the system library.

## Quick Start
### 1. Basic Setup
```python
import discord
from discord.ext import commands
from scoria import Node, ScoriaClient, Track

intents = discord.Intents.default()
intents.message_content = True
bot = commands.Bot(command_prefix="!", intents=intents)

@bot.event
async def on_ready():
    print(f"Logged in as {bot.user}")

# Initialize Scoria client (connects to AstraLink nodes)
scoria = ScoriaClient(bot=bot, nodes=["http://localhost:9000"])  # Or auto-discover via Redis
await scoria.start()

@bot.command()
async def play(ctx, *, query: str):
    guild = ctx.guild
    if guild is None:
        await ctx.send("Not in a guild!")
        return

    # Get or create player
    player = scoria.get_player(guild.id)
    if not player.is_connected:
        # Connect voice (Scoria handles AstraLink TCP internally via custom sink)
        await player.connect(ctx.voice_client)

    # Load tracks and play
    tracks = await player.load_tracks(query)  # Resolves via AstraLink
    if tracks:
        await player.play(tracks[0])
        await ctx.send(f"Playing: {tracks[0].title}")
    else:
        await ctx.send("No tracks found!")

@bot.command()
async def skip(ctx):
    player = scoria.get_player(ctx.guild.id)
    await player.skip()
    await ctx.send("Skipped!")

@bot.command()
async def stop(ctx):
    player = scoria.get_player(ctx.guild.id)
    await player.stop()
    await ctx.send("Stopped!")

bot.run("YOUR_BOT_TOKEN")
```

### 2. Advanced: Multi-Node & WS Updates
```python
# Auto-discover nodes from Redis (AstraLink default)
scoria = ScoriaClient(bot=bot, redis_url="redis://localhost:6379")

# Listen to WS events
@scoria.event
async def on_track_start(player, track):
    channel = player.guild.text_channels[0]  # Or your channel
    await channel.send(f"Now playing: {track.title}")

@scoria.event
async def on_queue_end(player):
    await player.guild.text_channels[0].send("Queue finished! 🎉")

# Custom voice sink for PCM -> Opus (no FFmpeg, pure Python encoding via opuslib)
# Scoria auto-creates the sink and handles piping
```

### 3. Node Configuration
Scoria connects to AstraLink nodes:
- **Single Node**: `nodes=["http://node1:9000"]`
- **Multiple**: `nodes=["http://node1:9000", "http://node2:9001"]`
- **Auto-Discover**: `redis_url="redis://your-redis:6379"` (queries `/nodes` endpoint).
- Resumable sessions, penalties for load balancing (like Pomice).

## API Overview
### ScoriaClient
- `async def start(nodes: list[str] | None = None, redis_url: str | None = None)`: Connect to nodes.
- `get_player(guild_id: int) -> Player`: Get/create player.
- Events: `on_track_start`, `on_track_end`, `on_queue_end`, `on_error`.

### Node
- Manages HTTP/WS/TCP connection to one AstraLink node.
- `load_tracks(query: str, source: str = "youtube") -> list[Track]`: POST to `/resolve`.
- `enqueue(guild_id: int, tracks: list[Track], user_id: int)`: Enqueue via `/enqueue`.
- Internal: Handles redirects to assigned node, WS subscriptions.

### Player (Per-Guild)
- `connect(voice_client: discord.VoiceClient)`: Connects voice, starts TCP stream, sets custom `PCMSink`.
- `load_tracks(query: str) -> list[Track]`: Loads and auto-enqueues.
- Controls: `play(track: Track)`, `pause()`, `resume()`, `skip()`, `stop()`, `clear_queue()`, `set_volume(vol: int)`.
- Properties: `queue: Queue`, `current: Track | None`, `is_playing: bool`, `is_paused: bool`.
- `add_event_listener(event: str, callback)`: For WS updates.

### Track
- Dataclass mirroring AstraLink: `title`, `url`, `duration`, `source`, etc.
- From JSON response.

### PCMSink (Custom discord.AudioSink)
- Connects TCP to `node.host:audio_port`.
- Receives raw PCM (s16le, 48kHz stereo), encodes to Opus using `opuslib` (no FFmpeg).
- Handles 20ms frames (3840 bytes PCM -> variable Opus packet).
- `async def write_audio(self, data: bytes)`: Internal encoding and piping.
- Automatic reconnection on errors.

### Queue
- FIFO queue of `QueueItem` (Track + requester_id).
- `add(items: list[QueueItem])`, `remove(index: int)`, `clear()`.

## Differences from Pomice
- **Audio Protocol**: AstraLink uses TCP raw PCM vs. Lavalink's WebSocket Opus. Scoria encodes PCM to Opus in Python using `opuslib` (no external FFmpeg process).
- **Multi-Node**: Leverages AstraLink's Redis discovery and guild assignment (no manual sharding).
- **API Mapping**: 
  - Resolve: `/resolve` (query + source hint).
  - Enqueue: `/enqueue` with position, user_id.
  - Actions: `/actions` (play, pause, skip, stop, clear, volume).
  - State: `/state` + WS for updates.
  - No built-in search plugins (use AstraLink's YT/Spotify/SC).
- **Guild Routing**: Automatic redirect handling to assigned node (from state).
- **Error Resilience**: Mirrors AstraLink's retries/skips; Scoria re-assigns on node failure.
- **No FFmpeg**: Pure Python Opus encoding (requires libopus system lib for `opuslib`).

## Requirements
- **Python 3.10+**
- **libopus**: System library for Opus encoding (e.g., `sudo apt install libopus0 libopus-dev` on Linux).
- **AstraLink Nodes**: Running with Redis shared (for multi-node).
- **Discord Bot**: With voice intents enabled.

## Development
- Run with uv: `uv sync` (installs deps), `uv run python bot.py`.
- Tests: `uv run pytest`.
- Lint: `uv run ruff check .`, `uv run black .`.
- Build: `uv build`.

## License
MIT. See LICENSE.

For issues or contributions, open a PR!
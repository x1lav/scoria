from __future__ import annotations

from abc import ABC
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from discord import Client

    from .player import Player
    from .track import Track


class ScoriaEvent(ABC):
    name: str = "event"

    def dispatch(self, bot: Client) -> None:
        bot.dispatch(f"scoria_{self.name}", *self._handler_args())

    def _handler_args(self) -> tuple:
        return ()


class TrackStartEvent(ScoriaEvent):
    name = "track_start"

    def __init__(self, player: Player, track: Track) -> None:
        self.player = player
        self.track = track

    def _handler_args(self) -> tuple:
        return (self.player, self.track)


class TrackEndEvent(ScoriaEvent):
    name = "track_end"

    def __init__(self, player: Player, track: Track) -> None:
        self.player = player
        self.track = track

    def _handler_args(self) -> tuple:
        return (self.player, self.track)


class QueueEndEvent(ScoriaEvent):
    name = "queue_end"

    def __init__(self, player: Player) -> None:
        self.player = player

    def _handler_args(self) -> tuple:
        return (self.player,)

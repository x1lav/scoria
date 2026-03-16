from dataclasses import dataclass
from enum import Enum
from typing import Optional


class TrackSource(str, Enum):
    YOUTUBE = "youtube"
    SPOTIFY = "spotify"
    SOUNDCLOUD = "soundcloud"


@dataclass
class Track:
    id: str
    title: str
    url: str
    thumbnail: Optional[str] = None
    duration_ms: Optional[int] = None
    source: TrackSource = TrackSource.YOUTUBE
    original_url: Optional[str] = None
    artist: Optional[str] = None

    @classmethod
    def from_dict(cls, data: dict) -> "Track":
        if not data:
            return None
        return cls(
            id=data["id"],
            title=data["title"],
            url=data["url"],
            thumbnail=data.get("thumbnail"),
            duration_ms=data.get("duration_ms"),
            source=TrackSource(data.get("source", "youtube").lower()),
            original_url=data.get("original_url"),
            artist=data.get("artist"),
        )


@dataclass
class QueueItem:
    track: Track
    requested_by: int

    @classmethod
    def from_dict(cls, data: dict) -> "QueueItem":
        return cls(
            track=Track.from_dict(data["track"]),
            requested_by=data["requested_by"],
        )

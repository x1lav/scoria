import random
from typing import Iterator, List, Optional

from .track import QueueItem, Track


class Queue:
    def __init__(self) -> None:
        self._items: List[QueueItem] = []

    def __len__(self) -> int:
        return len(self._items)

    def __bool__(self) -> bool:
        return bool(self._items)

    def __iter__(self) -> Iterator[QueueItem]:
        return iter(self._items)

    def __getitem__(self, index: int) -> QueueItem:
        return self._items[index]

    @property
    def is_empty(self) -> bool:
        return len(self._items) == 0

    @property
    def count(self) -> int:
        return len(self._items)

    @property
    def items(self) -> List[QueueItem]:
        return self._items.copy()

    @property
    def tracks(self) -> List[Track]:
        return [item.track for item in self._items]

    def put(self, item: QueueItem) -> None:
        self._items.append(item)

    def put_at(self, index: int, item: QueueItem) -> None:
        self._items.insert(max(0, index), item)

    def get(self) -> Optional[QueueItem]:
        if not self._items:
            return None
        return self._items.pop(0)

    def pop(self) -> Optional[QueueItem]:
        if not self._items:
            return None
        return self._items.pop()

    def remove(self, index: int) -> Optional[QueueItem]:
        if index < 0 or index >= len(self._items):
            return None
        return self._items.pop(index)

    def shuffle(self) -> None:
        random.shuffle(self._items)

    def clear(self) -> None:
        self._items.clear()

    def _sync(self, items: List[dict]) -> None:
        self._items = [QueueItem.from_dict(item) for item in items]

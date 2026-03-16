import logging
from typing import Dict, Optional

import discord

from .node import Node
from .player import Player

logger = logging.getLogger(__name__)


class NodePool:
    _nodes: Dict[str, Node] = {}
    _players: Dict[int, Player] = {}
    _bot: Optional[discord.Client] = None

    @classmethod
    async def create_node(
        cls,
        bot: discord.Client,
        host: str,
        http_port: int = 9000,
        audio_port: int = 9001,
        token: str = "changeme",
        identifier: Optional[str] = None,
    ) -> Node:
        cls._bot = bot
        node = Node(
            host=host,
            http_port=http_port,
            audio_port=audio_port,
            token=token,
            identifier=identifier,
        )
        await node.connect()
        cls._nodes[node.identifier] = node
        logger.info("Node created: %s", node.identifier)
        return node

    @classmethod
    def get_node(cls, identifier: Optional[str] = None) -> Optional[Node]:
        if not cls._nodes:
            return None
        if identifier:
            return cls._nodes.get(identifier)
        return next(iter(cls._nodes.values()))

    @classmethod
    def get_player(cls, guild_id: int) -> Optional[Player]:
        return cls._players.get(guild_id)

    @classmethod
    def create_player(cls, guild_id: int, node: Optional[Node] = None) -> Player:
        if guild_id in cls._players:
            return cls._players[guild_id]

        if not node:
            node = cls.get_node()
        if not node:
            raise ValueError("No nodes available")
        if not cls._bot:
            raise ValueError("No bot instance - call create_node first")

        player = Player(bot=cls._bot, guild_id=guild_id, node=node)
        cls._players[guild_id] = player
        return player

    @classmethod
    async def remove_player(cls, guild_id: int) -> None:
        player = cls._players.pop(guild_id, None)
        if not player:
            return
        await player.disconnect()

    @classmethod
    async def disconnect(cls) -> None:
        for guild_id in list(cls._players.keys()):
            await cls.remove_player(guild_id)
        for node in cls._nodes.values():
            await node.close()
        cls._nodes.clear()

from typing import Any, Optional

from src.clients.composio import AsyncComposio, get_composio_client


class ComposioCatalog:
    def __init__(self, client: AsyncComposio | None = None):
        self.client = client or get_composio_client()

    async def get_toolkit_tools(
        self,
        toolkit_slug: str,
        limit: int = 1000,
    ) -> list[Any]:
        return await self.client.tools.get_raw_composio_tools(
            toolkits=[toolkit_slug.lower()],
            limit=limit,
        )

    async def get_tools(
        self,
        tool_slugs: list[str],
    ) -> list[Any]:
        if not tool_slugs:
            return []

        return await self.client.tools.get_raw_composio_tools(
            tools=tool_slugs,
        )

    async def get_tool(self, tool_slug: str) -> Any:
        return await self.client.tools.get_raw_composio_tool_by_slug(
            tool_slug
        )
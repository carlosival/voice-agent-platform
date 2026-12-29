
import logging
import uuid
import copy
from typing import Optional, Dict, Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.persistence.models import AgentToolAssociation, Tool

logger = logging.getLogger(__name__)


class ToolRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_tool(self, tool: Tool) -> Tool:
        """Add a tool to the current transaction."""
        self.db.add(tool)
        await self.db.flush()

        logger.info("Created tool %s", tool.id)
        return tool

    async def bind_agent_tool(
        self,
        agent_tool_assoc: AgentToolAssociation,
    ) -> AgentToolAssociation:
        """Add an agent-tool association to the current transaction."""
        self.db.add(agent_tool_assoc)
        await self.db.flush()

        logger.info(
            "Created agent tool binding %s",
            agent_tool_assoc.id,
        )
        return agent_tool_assoc

    async def get_tool_by_id(
        self,
        tool_id: uuid.UUID,
    ) -> Optional[Tool]:
        result = await self.db.execute(
            select(Tool).where(Tool.id == tool_id)
        )
        return result.scalar_one_or_none()

    async def get_tools_by_ids(
        self,
        tool_ids: list[uuid.UUID],
    ) -> list[Tool]:

        result = await self.db.execute(
            select(Tool).where(Tool.id.in_(tool_ids))
        )

        return list(result.scalars().all())


    async def get_tool_by_name(
        self,
        name: str,
    ) -> Optional[Tool]:
        result = await self.db.execute(
            select(Tool).where(Tool.name == name)
        )
        return result.scalar_one_or_none()

    async def get_agent_tool_association(
        self,
        agent_id: uuid.UUID,
        tool_id: uuid.UUID,
    ) -> Optional[AgentToolAssociation]:
        result = await self.db.execute(
            select(AgentToolAssociation).where(
                AgentToolAssociation.agent_id == agent_id,
                AgentToolAssociation.tool_id == tool_id,
            )
        )
        return result.scalar_one_or_none()

    async def list_tools_for_agent(
        self,
        agent_id: uuid.UUID,
    ) -> list[Tool]:
        stmt = (
            select(Tool)
            .join(
                AgentToolAssociation,
                AgentToolAssociation.tool_id == Tool.id,
            )
            .where(AgentToolAssociation.agent_id == agent_id)
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def update_tool(
        self,
        tool_id: uuid.UUID,
        updates: Dict[str, Any],
    ) -> Optional[Tool]:
        tool = await self.get_tool_by_id(tool_id)

        if tool is None:
            return None

        for key, value in copy.deepcopy(updates).items():
            if hasattr(tool, key) and key != "id":
                setattr(tool, key, value)

        await self.db.flush()

        logger.info("Updated tool %s", tool_id)
        return tool

    async def delete_tool(self, tool_id: uuid.UUID) -> bool:
        tool = await self.get_tool_by_id(tool_id)

        if tool is None:
            return False

        await self.db.delete(tool)
        await self.db.flush()

        logger.info("Deleted tool %s", tool_id)
        return True





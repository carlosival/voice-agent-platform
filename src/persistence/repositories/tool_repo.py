import logging, uuid, copy
from typing import Optional, Tuple, Dict, Any
from sqlalchemy import select, and_
from sqlalchemy.orm import joinedload, selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from src.persistence.models import Agent, AgentToolAssociation, Tool

logger = logging.getLogger(__name__)


class ToolRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_tool(self, tool: Tool) -> Tool:
        """Persist a new Tool and return it with DB-generated fields populated."""
        try:
            self.db.add(tool)
            await self.db.commit()
            await self.db.refresh(tool)
            logger.info("Created tool %s", tool.id)
            return tool
        except IntegrityError:
            await self.db.rollback()
            logger.exception("Integrity error while creating tool %s", tool.id)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error while creating tool")
            raise

    async def bind_agent_tool(self, agent_tool_assoc: AgentToolAssociation) -> AgentToolAssociation:
        try:
            self.db.add(agent_tool_assoc)
            await self.db.commit()
            await self.db.refresh(agent_tool_assoc)
            logger.info("Created agent tool binding %s", agent_tool_assoc.id)
            return agent_tool_assoc
        except IntegrityError:
            await self.db.rollback()
            logger.exception("Integrity error while binding agent %s tool %s", agent_tool_assoc.agent_id, agent_tool_assoc.tool_id)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error while creating tool")
            raise
           

    async def get_tool_by_id(self, tool_id: uuid.UUID) -> Optional[Tool]:
        result = await self.db.execute(select(Tool).where(Tool.id == tool_id))
        return result.scalar_one_or_none()

    async def get_tool_by_name(self, name: str) -> Optional[Tool]:
        result = await self.db.execute(select(Tool).where(Tool.name == name))
        return result.scalar_one_or_none()

    async def list_tools_for_agent(self, agent_id: uuid.UUID) -> list[Tool]:
        stmt = (
            select(Tool)
            .join(AgentToolAssociation, AgentToolAssociation.tool_id == Tool.id)
            .where(AgentToolAssociation.agent_id == agent_id)
        )
        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def update_tool(self, tool_id: uuid.UUID, updates: Dict[str, Any]) -> Optional[Tool]:
        tool = await self.get_tool_by_id(tool_id)
        if tool is None:
            return None

        for key, value in copy.deepcopy(updates).items():
            if hasattr(tool, key) and key != "id":
                setattr(tool, key, value)

        try:
            await self.db.commit()
            await self.db.refresh(tool)
            return tool
        except Exception:
            await self.db.rollback()
            logger.exception("Failed to update tool %s", tool_id)
            raise

    async def delete_tool(self, tool_id: uuid.UUID) -> bool:
        tool = await self.get_tool_by_id(tool_id)
        if tool is None:
            return False
        try:
            await self.db.delete(tool)
            await self.db.commit()
            return True
        except Exception:
            await self.db.rollback()
            logger.exception("Failed to delete tool %s", tool_id)
            raise




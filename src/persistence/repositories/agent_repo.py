
import logging
import uuid

from typing import Optional, Sequence

from sqlalchemy import select, desc
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.persistence.models import Agent, PromptVersion


logger = logging.getLogger(__name__)


class AgentRepository:

    def __init__(self, db: AsyncSession):
        self.db = db

    # ---------------------------------------------------------
    # Agent CRUD
    # ---------------------------------------------------------

    async def create_agent(self, agent: Agent) -> Agent:
        try:
            self.db.add(agent)
            await self.db.flush()

            logger.info("Created agent id=%s name=%s", agent.id, agent.name)

            return agent

        except SQLAlchemyError:
            logger.exception("Database error creating agent")
            raise

    async def get_agent(
        self,
        agent_id: uuid.UUID,
        *,
        with_relationships: bool = False,
    ) -> Optional[Agent]:

        stmt = select(Agent).where(Agent.id == agent_id)

        if with_relationships:
            stmt = stmt.options(
                selectinload(Agent.prompt_version),
                selectinload(Agent.agent_tools),
                selectinload(Agent.user_associations),
            )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_agent_by_name(self, name: str) -> Optional[Agent]:

        stmt = select(Agent).where(Agent.name == name)

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def list_agents(self) -> Sequence[Agent]:

        stmt = select(Agent).order_by(desc(Agent.created_at))

        result = await self.db.execute(stmt)

        return result.scalars().all()

    async def update_agent(self, agent: Agent) -> Agent:
        try:
            await self.db.flush()

            logger.info("Updated agent id=%s", agent.id)

            return agent

        except SQLAlchemyError:
            logger.exception("Database error updating agent id=%s", agent.id)
            raise


    async def get_agent_for_update(
        self,
        agent_id: uuid.UUID,
    ) -> Optional[Agent]:

        stmt = (
            select(Agent)
            .where(Agent.id == agent_id)
            .with_for_update()
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def delete_agent(self, agent_id: uuid.UUID) -> bool:

        agent = await self.get_agent(agent_id)

        if agent is None:
            return False

        try:
            await self.db.delete(agent)
            await self.db.flush()

            logger.info("Deleted agent id=%s", agent_id)

            return True

        except SQLAlchemyError:
            logger.exception("Database error deleting agent id=%s", agent_id)
            raise

    async def get_prompt_version(
        self,
        version_id: uuid.UUID,
    ) -> Optional[PromptVersion]:

        stmt = select(PromptVersion).where(
            PromptVersion.id == version_id
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_agents_by_prompt_version(
        self,
        version_id: uuid.UUID,
    ) -> Sequence[Agent]:

        stmt = (
            select(Agent)
            .where(Agent.prompt_version_id == version_id)
            .order_by(desc(Agent.created_at))
        )

        result = await self.db.execute(stmt)

        return result.scalars().all()


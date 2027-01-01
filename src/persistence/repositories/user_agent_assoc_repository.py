import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.persistence.models import (
    UserAgentAssociation,
    Agent,
    PromptVersion,
)

logger = logging.getLogger(__name__)


class UserAgentAssociationRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    def _prompt_loading_options(self):
        return (
            selectinload(UserAgentAssociation.agent)
            .selectinload(Agent.prompt_version)
            .selectinload(PromptVersion.prompt)
        )

    async def create(
        self,
        association: UserAgentAssociation,
    ) -> UserAgentAssociation:
        """Persist a new user-agent association."""
        try:
            self.db.add(association)
            await self.db.flush()

            logger.info(
                "Created user-agent association id=%s, public_key_id=%s, agent_id=%s",
                association.id,
                association.public_key_id,
                association.agent_id,
            )

            return association

        except IntegrityError:
            logger.exception(
                "Integrity error creating user-agent association "
                "public_key_id=%s, agent_id=%s",
                association.public_key_id,
                association.agent_id,
            )
            raise

        except SQLAlchemyError:
            logger.exception("Database error creating user-agent association")
            raise

    async def get_by_id(
        self,
        association_id: UUID,
    ) -> UserAgentAssociation | None:
        stmt = select(UserAgentAssociation).where(
            UserAgentAssociation.id == association_id
        ).options(*self._prompt_loading_options())

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_public_key_and_agent(
        self,
        public_key_id: UUID,
        agent_id: UUID,
    ) -> UserAgentAssociation | None:
        stmt = select(UserAgentAssociation).where(
            UserAgentAssociation.public_key_id == public_key_id,
            UserAgentAssociation.agent_id == agent_id,
        ).options(*self._prompt_loading_options())

        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list_by_public_key(
        self,
        public_key_id: UUID,
    ) -> list[UserAgentAssociation]:
        stmt = (
            select(UserAgentAssociation)
            .where(UserAgentAssociation.public_key_id == public_key_id)
            .order_by(UserAgentAssociation.created_at.desc())
            .options(*self._prompt_loading_options())
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def list_by_agent(
        self,
        agent_id: UUID,
    ) -> list[UserAgentAssociation]:
        stmt = (
            select(UserAgentAssociation)
            .where(UserAgentAssociation.agent_id == agent_id)
            .order_by(UserAgentAssociation.created_at.desc())
            .options(*self._prompt_loading_options())
        )

        result = await self.db.execute(stmt)
        return list(result.scalars().all())

    async def update(
        self,
        association: UserAgentAssociation,
    ) -> UserAgentAssociation:
        """Flush changes to an already tracked association."""
        try:
            await self.db.flush()

            logger.info(
                "Updated user-agent association id=%s",
                association.id,
            )

            return association

        except IntegrityError:
            logger.exception(
                "Integrity error updating user-agent association id=%s",
                association.id,
            )
            raise

        except SQLAlchemyError:
            logger.exception(
                "Database error updating user-agent association id=%s",
                association.id,
            )
            raise

    async def delete(
        self,
        association: UserAgentAssociation,
    ) -> None:
        try:
            await self.db.delete(association)
            await self.db.flush()

            logger.info(
                "Deleted user-agent association id=%s",
                association.id,
            )

        except SQLAlchemyError:
            logger.exception(
                "Database error deleting user-agent association id=%s",
                association.id,
            )
            raise
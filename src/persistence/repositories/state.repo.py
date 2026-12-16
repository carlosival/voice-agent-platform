import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.persistence.models import State

logger = logging.getLogger(__name__)


class StateRepository:

    def __init__(self, db: AsyncSession):
        self.db = db

    async def create_state(self, state: State) -> State:
        """
        Persist a new state.

        The caller owns the transaction.
        Uses flush() to populate generated fields without committing.
        """
        try:
            self.db.add(state)
            await self.db.flush()

            logger.info(
                "Created state id=%s prompt_version_id=%s",
                state.id,
                state.prompt_version_id,
            )

            return state

        except IntegrityError:
            logger.exception(
                "Integrity error while creating state "
                "for prompt_version_id=%s",
                state.prompt_version_id,
            )
            raise

        except SQLAlchemyError:
            logger.exception(
                "Database error while creating state "
                "for prompt_version_id=%s",
                state.prompt_version_id,
            )
            raise

    async def get_by_id(self, state_id: UUID) -> State | None:
        """Retrieve a state by its ID."""

        stmt = select(State).where(State.id == state_id)

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_by_prompt_version_id(
        self,
        prompt_version_id: UUID,
    ) -> State | None:
        """Retrieve the state associated with a prompt version."""

        stmt = select(State).where(
            State.prompt_version_id == prompt_version_id
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def update_state(
        self,
        state: State,
    ) -> State:
        """
        Update an existing state.

        The supplied ORM object must belong to this session.
        """
        try:
            await self.db.flush()

            logger.info("Updated state id=%s", state.id)

            return state

        except SQLAlchemyError:
            logger.exception(
                "Database error while updating state id=%s",
                state.id,
            )
            raise

    async def delete_state(self, state: State) -> None:
        """Delete a state."""

        try:
            await self.db.delete(state)
            await self.db.flush()

            logger.info("Deleted state id=%s", state.id)

        except SQLAlchemyError:
            logger.exception(
                "Database error while deleting state id=%s",
                state.id,
            )
            raise


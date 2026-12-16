
import logging
from typing import Any
from uuid import UUID

from src.persistence.models import State
from src.repositories.state_repository import StateRepository

logger = logging.getLogger(__name__)


class StateService:

    def __init__(self, repo: StateRepository):
        self.repo = repo

    async def create_state(
        self,
        prompt_version_id: UUID,
        state_schema: dict[str, Any] | None = None,
    ) -> State:
        """
        Create a state for a prompt version.

        Each prompt version can have only one state.
        """

        if state_schema is not None and not isinstance(state_schema, dict):
            raise ValueError("state_schema must be a JSON object.")

        existing = await self.repo.get_by_prompt_version_id(
            prompt_version_id
        )

        if existing is not None:
            raise ValueError(
                f"A state already exists for prompt version "
                f"{prompt_version_id}."
            )

        state = State(
            prompt_version_id=prompt_version_id,
            state_schema=state_schema or {},
        )

        state = await self.repo.create_state(state)

        logger.info(
            "Created state %s for prompt version %s",
            state.id,
            prompt_version_id,
        )

        return state

    async def get_state(
        self,
        prompt_version_id: UUID,
    ) -> State | None:
        """Get the state associated with a prompt version."""

        return await self.repo.get_by_prompt_version_id(
            prompt_version_id
        )

    async def get_state_by_id(
        self,
        state_id: UUID,
    ) -> State | None:
        """Get a state by its ID."""

        return await self.repo.get_by_id(state_id)

    async def update_state(
        self,
        prompt_version_id: UUID,
        state_schema: dict[str, Any],
    ) -> State:
        """
        Replace the complete state_schema of an existing state.
        """

        if not isinstance(state_schema, dict):
            raise ValueError("state_schema must be a JSON object.")

        state = await self.repo.get_by_prompt_version_id(
            prompt_version_id
        )

        if state is None:
            raise ValueError(
                f"No state found for prompt version {prompt_version_id}."
            )

        state.state_schema = state_schema

        state = await self.repo.update_state(state)

        logger.info(
            "Updated state %s for prompt version %s",
            state.id,
            prompt_version_id,
        )

        return state

    async def delete_state(
        self,
        prompt_version_id: UUID,
    ) -> None:
        """Delete the state associated with a prompt version."""

        state = await self.repo.get_by_prompt_version_id(
            prompt_version_id
        )

        if state is None:
            raise ValueError(
                f"No state found for prompt version {prompt_version_id}."
            )

        await self.repo.delete_state(state)

        logger.info(
            "Deleted state %s for prompt version %s",
            state.id,
            prompt_version_id,
        )

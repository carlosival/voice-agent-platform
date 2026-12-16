
from typing import Optional, Union, Sequence

from sqlalchemy import select, desc
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from src.persistence.models import Prompt, PromptVersion


logger = logging.getLogger(__name__)

class PromptRepository:
    def __init__(self, db: AsyncSession):
        self.db = db


    # ---------------------------------------------------------
    # PROMPT
    # ---------------------------------------------------------

    async def create_prompt(
        self,
        prompt: Prompt,
    ) -> Prompt:
        """Add a new prompt to the current transaction."""

        try:
            self.db.add(prompt)
            await self.db.flush()

            logger.info(
                "Created prompt id=%s",
                prompt.id,
            )

            return prompt

        except IntegrityError:
            logger.exception(
                "Integrity error creating prompt id=%s",
                prompt.id,
            )
            raise

        except SQLAlchemyError:
            logger.exception(
                "Database error creating prompt id=%s",
                prompt.id,
            )
            raise

    async def get_prompt(
        self,
        prompt_id: uuid.UUID,
        *,
        with_versions: bool = False,
    ) -> Optional[Prompt]:
        """Retrieve a prompt by ID."""

        stmt = select(Prompt).where(
            Prompt.id == prompt_id
        )

        if with_versions:
            stmt = stmt.options(
                selectinload(Prompt.versions)
            )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_prompt_by_name(
        self,
        name: str,
    ) -> Optional[Prompt]:
        """Retrieve a prompt by its name."""

        stmt = select(Prompt).where(
            Prompt.name == name
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def update_prompt(
        self,
        prompt: Prompt,
    ) -> Prompt:
        """Update an existing prompt."""

        try:
            await self.db.flush()

            logger.info(
                "Updated prompt id=%s",
                prompt.id,
            )

            return prompt

        except IntegrityError:
            logger.exception(
                "Integrity error updating prompt id=%s",
                prompt.id,
            )
            raise

        except SQLAlchemyError:
            logger.exception(
                "Database error updating prompt id=%s",
                prompt.id,
            )
            raise

    async def delete_prompt(
        self,
        prompt_id: uuid.UUID,
    ) -> bool:
        """Delete a prompt."""

        prompt = await self.get_prompt(prompt_id)

        if prompt is None:
            return False

        await self.db.delete(prompt)
        await self.db.flush()

        logger.info(
            "Deleted prompt id=%s",
            prompt.id,
        )

        return True

    # ---------------------------------------------------------
    # PROMPT VERSION
    # ---------------------------------------------------------

    async def create_prompt_version(
        self,
        prompt_version: PromptVersion,
    ) -> PromptVersion:
        """Add a new immutable prompt version."""

        try:
            self.db.add(prompt_version)
            await self.db.flush()

            logger.info(
                "Created prompt version id=%s prompt_id=%s",
                prompt_version.id,
                prompt_version.prompt_id,
            )

            return prompt_version

        except IntegrityError:
            logger.exception(
                "Integrity error creating prompt version id=%s",
                prompt_version.id,
            )
            raise

        except SQLAlchemyError:
            logger.exception(
                "Database error creating prompt version id=%s",
                prompt_version.id,
            )
            raise

    async def get_prompt_version(
        self,
        version_id: UUIDReference,
    ) -> Optional[PromptVersion]:
        """Retrieve a prompt version by ID."""

        stmt = select(PromptVersion).where(
            PromptVersion.id == self._to_uuid(version_id)
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_versions(
        self,
        prompt_id: UUIDReference,
    ) -> Sequence[PromptVersion]:
        """Retrieve all versions of a prompt."""

        stmt = (
            select(PromptVersion)
            .where(
                PromptVersion.prompt_id == self._to_uuid(prompt_id)
            )
            .order_by(desc(PromptVersion.version))
        )

        result = await self.db.execute(stmt)

        return result.scalars().all()

    async def get_latest_version(
        self,
        prompt_id: uuid.UUID,
    ) -> Optional[PromptVersion]:
        """Retrieve the latest version of a prompt."""

        stmt = (
            select(PromptVersion)
            .where(
                PromptVersion.prompt_id == prompt_id
            )
            .order_by(desc(PromptVersion.version))
            .limit(1)
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def get_version_by_number(
        self,
        prompt_id: UUIDReference,
        version: int,
    ) -> Optional[PromptVersion]:
        """Retrieve a specific prompt version."""

        stmt = select(PromptVersion).where(
            PromptVersion.prompt_id == self._to_uuid(prompt_id),
            PromptVersion.version == version,
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()

    async def create_prompt_version(self, prompt_version: PromptVersion):

        """Persist a new Tool and return it with DB-generated fields populated."""
        try:
            self.db.add(prompt_version)
            await self.db.commit()
            await self.db.refresh(prompt_version)
            logger.info("Created tool %s", prompt_version.id)
            return prompt
        except IntegrityError:
            await self.db.rollback()
            logger.exception("Integrity error while creating prompt %s", prompt_version.id)
            raise
        except Exception:
            await self.db.rollback()
            logger.exception("Unexpected error while creating tool")
            raise

    async def get_prompt_for_update(
        self,
        prompt_id: uuid.UUID,
    ) -> Optional[Prompt]:

        stmt = (
            select(Prompt)
            .where(
                Prompt.id == prompt_id
            )
            .with_for_update()
        )

        result = await self.db.execute(stmt)

        return result.scalar_one_or_none()
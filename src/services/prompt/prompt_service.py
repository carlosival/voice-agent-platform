
import logging
import uuid

from typing import Any, Optional

from src.persistence.repositories.prompt_repo import PromptRepository
from src.persistence.models import Prompt, PromptVersion

logger = logging.getLogger(__name__)


class PromptService:

    def __init__(self, repo: Optional[PromptRepository] = None):
        self.repo = repo

    def _get_repo(self) -> PromptRepository:
        if self.repo is None:
            raise RuntimeError("PromptRepository has not been configured.")
        return self.repo

    # ---------------------------------------------------------
    # Prompt CRUD
    # ---------------------------------------------------------

    async def create_prompt(
        self,
        name: str,
        description: str
    ) -> Prompt:

        repo = self._get_repo()

        if not name or not name.strip():
            raise ValueError("Prompt name cannot be empty.")

        name = name.strip()

        existing = await repo.get_prompt_by_name(name)

        if existing:
            raise ValueError(f"Prompt '{name}' already exists.")

        prompt = Prompt(name=name,description=description)

        created = await repo.create_prompt(prompt)

        logger.info("Created prompt id=%s name=%s", created.id, name)

        return created

    async def get_prompt(
        self,
        prompt_id: uuid.UUID,
        with_versions: bool = False,
    ) -> Optional[Prompt]:

        repo = self._get_repo()

        return await repo.get_prompt(
            prompt_id,
            with_versions=with_versions,
        )

    async def get_prompt_by_name(
        self,
        name: str,
    ) -> Optional[Prompt]:

        repo = self._get_repo()

        if not name or not name.strip():
            raise ValueError("Prompt name cannot be empty.")

        return await repo.get_prompt_by_name(name.strip())

    async def list_prompts(self) -> list[Prompt]:

        repo = self._get_repo()

        return await repo.list_prompts()

    async def update_prompt(
        self,
        prompt_id: uuid.UUID,
        updates: dict[str, Any],
    ) -> Prompt:

        repo = self._get_repo()

        if not updates:
            raise ValueError("No prompt updates provided.")

        allowed_fields = {"name"}

        invalid_fields = set(updates) - allowed_fields

        if invalid_fields:
            raise ValueError(
                f"Fields cannot be updated: {', '.join(sorted(invalid_fields))}"
            )

        prompt = await repo.get_prompt_for_update(prompt_id)

        if prompt is None:
            raise ValueError(f"Prompt {prompt_id} not found.")

        if "name" in updates:
            name = updates["name"]

            if not isinstance(name, str) or not name.strip():
                raise ValueError("Prompt name cannot be empty.")

            name = name.strip()

            existing = await repo.get_prompt_by_name(name)

            if existing and existing.id != prompt.id:
                raise ValueError(f"Prompt '{name}' already exists.")

            prompt.name = name

        updated = await repo.update_prompt(prompt)

        logger.info("Updated prompt id=%s", prompt_id)

        return updated

    async def delete_prompt(
        self,
        prompt_id: uuid.UUID,
    ) -> bool:

        repo = self._get_repo()

        prompt = await repo.get_prompt(prompt_id)

        if prompt is None:
            return False

        deleted = await repo.delete_prompt(prompt_id)

        if deleted:
            logger.info("Deleted prompt id=%s", prompt_id)

        return deleted

    # ---------------------------------------------------------
    # Prompt Version Management
    # ---------------------------------------------------------

    async def create_prompt_version(
        self,
        prompt_id: uuid.UUID,
        content: str,
        input_schema: Optional[dict] = None,
        output_schema: Optional[dict] = None,
        strategy: str = "conversational",
        template_engine: str = "jinja",
    ) -> PromptVersion:

        repo = self._get_repo()

        if not content or not content.strip():
            raise ValueError("Prompt content cannot be empty.")

        # Lock parent prompt to serialize version creation.
        prompt = await repo.get_prompt_for_update(prompt_id)

        if prompt is None:
            raise ValueError(f"Prompt {prompt_id} not found.")

        # Read latest version while holding the parent lock.
        latest = await repo.get_latest_version(prompt_id)

        next_version = latest.version + 1 if latest else 1

        version = PromptVersion(
            prompt_id=prompt.id,
            version=next_version,
            content=content,
            input_schema=input_schema or {},
            output_schema=output_schema or {},
            strategy=strategy,
        )

        created_version = await repo.create_prompt_version(version)

        logger.info(
            "Created prompt version prompt_id=%s version=%s",
            prompt_id,
            next_version,
        )

        return created_version

    async def get_prompt_version(
        self,
        version_id: uuid.UUID,
    ) -> Optional[PromptVersion]:

        repo = self._get_repo()

        return await repo.get_prompt_version(version_id)

    async def get_versions(
        self,
        prompt_id: uuid.UUID,
    ) -> list[PromptVersion]:

        repo = self._get_repo()

        prompt = await repo.get_prompt(prompt_id)

        if prompt is None:
            raise ValueError(f"Prompt {prompt_id} not found.")

        return list(await repo.get_versions(prompt_id))

    async def get_latest_version(
        self,
        prompt_id: uuid.UUID,
    ) -> Optional[PromptVersion]:

        repo = self._get_repo()

        prompt = await repo.get_prompt(prompt_id)

        if prompt is None:
            raise ValueError(f"Prompt {prompt_id} not found.")

        return await repo.get_latest_version(prompt_id)

    async def get_version_by_number(
        self,
        prompt_id: uuid.UUID,
        version: int,
    ) -> Optional[PromptVersion]:

        repo = self._get_repo()

        if version < 1:
            raise ValueError("Version number must be greater than zero.")

        prompt = await repo.get_prompt(prompt_id)

        if prompt is None:
            raise ValueError(f"Prompt {prompt_id} not found.")

        return await repo.get_version_by_number(prompt_id, version)

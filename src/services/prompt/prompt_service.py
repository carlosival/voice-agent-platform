
from src.persistence.repositories.prompt_repo import PromptRepository
from typing import Optional
import logging, uuid

logger = logging.getLogger(__name__)

class PromptService:

    def __init__(self, repo: Optional[PromptRepository] = None):
        self.repo = repo


    async def create_prompt_version(
        self,
        prompt_id: uuid.UUID,
        content: str,
        input_schema: dict = None,
        output_schema: dict = None,
        strategy: str = "conversational",
    ) -> PromptVersion:

        # Lock the parent prompt to prevent concurrent version creation.
        prompt = await self.repo.get_prompt_for_update(prompt_id)

        if not prompt:
            raise ValueError("Prompt not found")

        # Get latest version.
        latest = await self.repo.get_latest_version(prompt_id)

        # Increment automatically.
        next_version = latest.version + 1 if latest else 1

        # Create new version.
        version = PromptVersion(
            prompt_id=prompt.id,
            version=next_version,
            content=content,
            input_schema=input_schema or {},
            output_schema=output_schema or {},
            strategy=strategy,
        )

        return await self.repo.create_prompt_version(version)
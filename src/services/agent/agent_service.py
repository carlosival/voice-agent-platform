
import logging
import uuid

from typing import Any, Optional

from src.persistence.repositories.agent_repo import AgentRepository
from src.persistence.models import Agent

logger = logging.getLogger(__name__)


class AgentService:

    def __init__(self, repo: Optional[AgentRepository] = None):
        self.repo = repo

    def _get_repo(self) -> AgentRepository:
        if self.repo is None:
            raise RuntimeError("AgentRepository has not been configured.")

        return self.repo

    # ---------------------------------------------------------
    # Agent CRUD
    # ---------------------------------------------------------

    async def create_agent(
        self,
        name: str,
        prompt_version_id: uuid.UUID,
        strategy: str = "conversational",
        models: Optional[dict] = None,
    ) -> Agent:

        repo = self._get_repo()

        if not name or not name.strip():
            raise ValueError("Agent name cannot be empty.")

        if not strategy or not strategy.strip():
            raise ValueError("Agent strategy cannot be empty.")

        if not isinstance(models if models is not None else {}, dict):
            raise ValueError("Agent models must be a JSON object.")

        # Validate the prompt version.
        prompt_version = await repo.get_prompt_version(prompt_version_id)

        if prompt_version is None:
            raise ValueError(
                f"Prompt version {prompt_version_id} not found."
            )

        agent = Agent(
            name=name.strip(),
            strategy=strategy.strip(),
            models=models or {},
            prompt_version_id=prompt_version.id,
        )

        created = await repo.create_agent(agent)

        logger.info(
            "Created agent id=%s name=%s prompt_version_id=%s",
            created.id,
            created.name,
            created.prompt_version_id,
        )

        return created

    async def get_agent(
        self,
        agent_id: uuid.UUID,
        with_relationships: bool = False,
    ) -> Optional[Agent]:

        repo = self._get_repo()

        return await repo.get_agent(
            agent_id,
            with_relationships=with_relationships,
        )

    async def get_agent_by_name(
        self,
        name: str,
    ) -> Optional[Agent]:

        repo = self._get_repo()

        if not name or not name.strip():
            raise ValueError("Agent name cannot be empty.")

        return await repo.get_agent_by_name(name.strip())

    async def list_agents(self) -> list[Agent]:

        repo = self._get_repo()

        return list(await repo.list_agents())

    async def update_agent(
        self,
        agent_id: uuid.UUID,
        updates: dict[str, Any],
    ) -> Agent:

        repo = self._get_repo()

        if not updates:
            raise ValueError("No agent updates provided.")

        allowed_fields = {
            "name",
            "strategy",
            "models",
            "prompt_version_id",
        }

        invalid_fields = set(updates) - allowed_fields

        if invalid_fields:
            raise ValueError(
                f"Fields cannot be updated: {', '.join(sorted(invalid_fields))}"
            )

        # Lock agent while updating it.
        agent = await repo.get_agent_for_update(agent_id)

        if agent is None:
            raise ValueError(f"Agent {agent_id} not found.")

        if "name" in updates:
            name = updates["name"]

            if not isinstance(name, str) or not name.strip():
                raise ValueError("Agent name cannot be empty.")

            agent.name = name.strip()

        if "strategy" in updates:
            strategy = updates["strategy"]

            if not isinstance(strategy, str) or not strategy.strip():
                raise ValueError("Agent strategy cannot be empty.")

            agent.strategy = strategy.strip()

        if "models" in updates:
            models = updates["models"]

            if not isinstance(models, dict):
                raise ValueError("Agent models must be a JSON object.")

            agent.models = models

        if "prompt_version_id" in updates:
            prompt_version_id = updates["prompt_version_id"]

            if isinstance(prompt_version_id, str):
                try:
                    prompt_version_id = uuid.UUID(prompt_version_id)
                except ValueError as exc:
                    raise ValueError("Invalid prompt_version_id.") from exc

            if not isinstance(prompt_version_id, uuid.UUID):
                raise ValueError("prompt_version_id must be a UUID.")

            prompt_version = await repo.get_prompt_version(
                prompt_version_id
            )

            if prompt_version is None:
                raise ValueError(
                    f"Prompt version {prompt_version_id} not found."
                )

            agent.prompt_version_id = prompt_version.id

        updated = await repo.update_agent(agent)

        logger.info("Updated agent id=%s", agent_id)

        return updated

    async def delete_agent(
        self,
        agent_id: uuid.UUID,
    ) -> bool:

        repo = self._get_repo()

        deleted = await repo.delete_agent(agent_id)

        if deleted:
            logger.info("Deleted agent id=%s", agent_id)

        return deleted

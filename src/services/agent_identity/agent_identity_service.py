
import logging
from typing import Any
from uuid import UUID

from src.models.user_agent_association import UserAgentAssociation
from src.persistence.repositories.user_agent_assoc_repository import (
    UserAgentAssociationRepository
)

logger = logging.getLogger(__name__)


class AgentIdentityService:

    def __init__(
        self,
        repo: UserAgentAssociationRepository,
    ):
        self.repo = repo

    async def bind_agent_identity(
        self,
        agent_id: UUID,
        user_public_key_id: UUID,
        custom_config_override: dict[str, Any] | None = None,
        tier: str = "free",
        region: list[str] | None = None,
        allowed_domains: list[str] | None = None,
    ) -> UserAgentAssociation:
        """
        Bind an agent to a public-key identity.

        Args:
            agent_id: Agent UUID.
            user_public_key_id: UserPublicKey UUID.
            custom_config_override: Optional JSON configuration overrides.
            tier: Subscription tier.
            region: Deployment regions.
            allowed_domains: Domains authorized to use this identity.

        Returns:
            Created UserAgentAssociation.
        """

        # Validate configuration, and extends
        if custom_config_override is not None:
            if not isinstance(custom_config_override, dict):
                raise ValueError(
                    "custom_config_override must be a JSON object."
                )

        if not tier or not tier.strip():
            raise ValueError("tier cannot be empty.")

        region = region if region is not None else ["global"]
        allowed_domains = (
            allowed_domains if allowed_domains is not None else []
        )

        if not all(isinstance(item, str) and item.strip() for item in region):
            raise ValueError("region must contain non-empty strings.")

        if not all(
            isinstance(item, str) and item.strip()
            for item in allowed_domains
        ):
            raise ValueError("allowed_domains must contain non-empty strings.")

        # Construct association
        association = UserAgentAssociation(
            agent_id=agent_id,
            public_key_id=user_public_key_id,
            custom_config_override=custom_config_override or {},
            tier=tier.strip(),
            region=region,
            allowed_domains=allowed_domains,
            is_enabled=True,
        )

        # Persist association
        association = await self.repo.create(association)

        logger.info(
            "Agent %s bound to identity %s",
            agent_id,
            user_public_key_id,
        )

        return association

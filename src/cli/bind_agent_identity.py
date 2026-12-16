
"""
Usage:

    python3 -m src.cli.bind_agent_identity \
        --agent-id 8d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx \
        --user-public-key-id 7d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx

    python3 -m src.cli.bind_agent_identity \
        --agent-id 8d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx \
        --user-public-key-id 7d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx \
        --custom-config-override '{"business_name":"Acme Corp"}' \
        --tier standard \
        --region '["eu-west-1"]' \
        --allowed-domains '["https://example.com"]'

    python3 -m src.cli.bind_agent_identity \
        --agent-id 8d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx \
        --user-public-key-id 7d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx \
        --custom-config-override ./config/agent.json \
        --tier standard \
        --region ./config/regions.json \
        --allowed-domains ./config/domains.json
"""

import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any
from uuid import UUID

from src.clients.database import get_async_session
from src.repositories.user_agent_association_repository import (
    UserAgentAssociationRepository,
)
from src.services.user_agent_association_service import (
    UserAgentAssociationService,
)

logger = logging.getLogger(__name__)


def load_json(
    value: str,
    argument_name: str,
) -> Any:
    """
    Load JSON from either an inline string or a file path.
    """

    path = Path(value)

    if path.is_file():
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(
                f"Cannot read {argument_name} file '{path}': {exc}"
            ) from exc
    else:
        content = value

    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON for {argument_name}: {exc}"
        ) from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Bind an agent to a public-key identity."
    )

    parser.add_argument(
        "--agent-id",
        required=True,
        type=UUID,
        help="Agent UUID.",
    )

    parser.add_argument(
        "--user-public-key-id",
        required=True,
        type=UUID,
        help="Public-key identity UUID.",
    )

    parser.add_argument(
        "--custom-config-override",
        default="{}",
        help="JSON object or path to a JSON file.",
    )

    parser.add_argument(
        "--tier",
        default="free",
        help="Subscription tier (default: free).",
    )

    parser.add_argument(
        "--region",
        default='["global"]',
        help='JSON array of regions (default: ["global"]).',
    )

    parser.add_argument(
        "--allowed-domains",
        default="[]",
        help="JSON array of allowed domains.",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )

    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:

    custom_config_override = load_json(
        args.custom_config_override,
        "--custom-config-override",
    )

    region = load_json(
        args.region,
        "--region",
    )

    allowed_domains = load_json(
        args.allowed_domains,
        "--allowed-domains",
    )

    if not isinstance(custom_config_override, dict):
        raise ValueError(
            "--custom-config-override must be a JSON object."
        )

    if not isinstance(region, list):
        raise ValueError("--region must be a JSON array.")

    if not isinstance(allowed_domains, list):
        raise ValueError("--allowed-domains must be a JSON array.")

    async with get_async_session() as db:
        async with db.begin():

            repo = UserAgentAssociationRepository(db)

            service = UserAgentAssociationService(repo)

            association = await service.bind_agent(
                agent_id=args.agent_id,
                user_public_key_id=args.user_public_key_id,
                custom_config_override=custom_config_override,
                tier=args.tier,
                region=region,
                allowed_domains=allowed_domains,
            )

    print("\nAgent successfully bound to identity.")
    print("-------------------------------------")
    print(f"Association ID: {association.id}")
    print(f"Agent ID:       {association.agent_id}")
    print(f"Identity ID:    {association.public_key_id}")
    print(f"Tier:           {association.tier}")
    print(f"Region:         {association.region}")
    print(f"Allowed domains:{association.allowed_domains}")
    print(f"Enabled:        {association.is_enabled}")

    return 0


async def main() -> int:
    args = parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        return await run(args)

    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130

    except Exception as exc:
        logger.debug(
            "Agent-identity binding failed",
            exc_info=True,
        )
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
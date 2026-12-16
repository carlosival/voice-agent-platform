"""
Usage:

    python3 -m src.cli.create_identity \
        --user-id 8d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx

    python3 -m src.cli.create_identity \
        --user-id 8d5e8b3a-xxxx-xxxx-xxxx-xxxxxxxxxxxx \
        --verbose
"""

import argparse
import asyncio
import logging
import sys
from uuid import UUID

from src.clients.database import get_async_session
from src.repositories.pk_repository import PKRepository
from src.services.public_key_service import PublicKeyService

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a platform identity and its credentials."
    )

    parser.add_argument(
        "--user-id",
        required=True,
        type=UUID,
        help="ID of the existing platform user.",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )

    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:

    async with get_async_session() as db:
        async with db.begin():

            repo = PKRepository(db)
            service = PublicKeyService(repo)

            credentials = await service.create_public_key(
                user_id=args.user_id,
            )

    print("\nIdentity created successfully.")
    print("--------------------------------")
    print(f"Identity ID: {credentials.id}")
    print(f"Public key:  {credentials.public_key}")
    print(f"Private key: {credentials.private_key}")

    print("\nIMPORTANT:")
    print("Store the private key securely.")
    print("It will not be displayed again.")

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
        logger.debug("Identity creation failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
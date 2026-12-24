"""
Usage:

    # Create a user
    python3 -m src.cli.manage_user create \
    --email "user@example.com"

    # Show by UUID
    python3 -m src.cli.manage_user show \
        --user-id YOUR_USER_UUID

    # Show by email
    python3 -m src.cli.manage_user show \
        --email "user@example.com"

    # List users
    python3 -m src.cli.manage_user list

    # List users with pagination
    python3 -m src.cli.manage_user list \
        --limit 20 \
        --offset 0

    # Delete a user
    python3 -m src.cli.manage_user delete \
        --user-id YOUR_USER_UUID

    # Enable debug logging
    python3 -m src.cli.manage_user -v list
"""

import argparse
import asyncio
import logging
import sys
from uuid import UUID

from src.clients.postgres_db import get_async_session
from src.persistence.repositories import UserRepository
from src.services.user.user_service import UserService

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Manage platform users."
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable debug logging.",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # CREATE
    create_parser = subparsers.add_parser(
        "create",
        help="Create a user.",
    )

    create_parser.add_argument(
        "--email",
        required=True,
        help="User email address.",
    )

    # SHOW
    show_parser = subparsers.add_parser(
        "show",
        help="Show user information.",
    )

    show_group = show_parser.add_mutually_exclusive_group(
        required=True
    )

    show_group.add_argument(
        "--user-id",
        type=UUID,
        help="User UUID.",
    )

    show_group.add_argument(
        "--email",
        help="User email address.",
    )

    # LIST
    list_parser = subparsers.add_parser(
        "list",
        help="List users.",
    )

    list_parser.add_argument(
        "--limit",
        type=int,
        default=100,
        help="Maximum number of users (default: 100).",
    )

    list_parser.add_argument(
        "--offset",
        type=int,
        default=0,
        help="Number of users to skip.",
    )

    # DELETE
    delete_parser = subparsers.add_parser(
        "delete",
        help="Delete a user.",
    )

    delete_parser.add_argument(
        "--user-id",
        required=True,
        type=UUID,
        help="User UUID.",
    )

    return parser.parse_args()


def print_user(user) -> None:
    print("\nUser information")
    print("----------------")
    print(f"ID:         {user.id}")
    print(f"Email:      {user.email}")
    print(
        f"Created at: "
        f"{user.created_at.isoformat() if user.created_at else 'N/A'}"
    )


def print_users(users) -> None:
    if not users:
        print("\nNo users found.")
        return

    print(f"\nFound {len(users)} user(s).\n")

    print(f"{'ID':<38} {'EMAIL':<35} {'CREATED AT'}")
    print("-" * 100)

    for user in users:
        created_at = (
            user.created_at.isoformat()
            if user.created_at
            else "N/A"
        )

        print(
            f"{str(user.id):<38} "
            f"{user.email:<35} "
            f"{created_at}"
        )


async def run(args: argparse.Namespace) -> int:

    async with get_async_session() as db:

        repo = UserRepository(db)
        service = UserService(repo)

        if args.command == "create":

            async with db.begin():
                user = await service.create_user(
                    email=args.email,
                )

            print("\nUser created successfully.")
            print_user(user)

        elif args.command == "show":

            if args.user_id:
                user = await service.get_user(args.user_id)
            else:
                user = await service.get_user_by_email(args.email)

            if user is None:
                raise ValueError("User not found.")

            print_user(user)

        elif args.command == "list":

            users = await service.list_users(
                limit=args.limit,
                offset=args.offset,
            )

            print_users(users)

        elif args.command == "delete":

            async with db.begin():
                await service.delete_user(
                    user_id=args.user_id,
                )

            print(f"\nUser {args.user_id} deleted successfully.")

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
        logger.debug("User management failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
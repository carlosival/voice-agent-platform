"""
Usage:

    # Create an identity
    python3 -m src.cli.manage_identity create \
        --user-id USER_UUID

    # List identities belonging to a user
    python3 -m src.cli.manage_identity list \
        --user-id USER_UUID

    # Rotate the key pair without changing identity or user ID
    python3 -m src.cli.manage_identity update \
        --identity-id IDENTITY_UUID \
        --rotate-key

    # Deactivate an identity
    python3 -m src.cli.manage_identity update \
        --identity-id IDENTITY_UUID \
        --disable

    # Activate an identity
    python3 -m src.cli.manage_identity update \
        --identity-id IDENTITY_UUID \
        --enable

    # Rotate and deactivate in one operation
    python3 -m src.cli.manage_identity update \
        --identity-id IDENTITY_UUID \
        --rotate-key \
        --disable

    # Delete an identity
    python3 -m src.cli.manage_identity delete \
        --identity-id IDENTITY_UUID

    # Enable debug logging
    python3 -m src.cli.manage_identity --verbose create \
        --user-id USER_UUID
"""

import argparse, asyncio, logging, sys

from uuid import UUID

from src.clients.postgres_db import get_async_session
from src.persistence.repositories import PKRepository
from src.services.public_key.pk_service import PublicKeyService

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Manage platform identities and credentials."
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
        help="Create a new identity.",
    )

    create_parser.add_argument(
        "--user-id",
        required=True,
        type=UUID,
        help="ID of the existing platform user.",
    )

    # LIST
    list_parser = subparsers.add_parser(
        "list",
        help="List identities belonging to a user.",
    )

    list_parser.add_argument(
        "--user-id",
        required=True,
        type=UUID,
        help="ID of the platform user.",
    )

    # UPDATE
    update_parser = subparsers.add_parser(
        "update",
        help="Update an existing identity.",
    )

    update_parser.add_argument(
        "--identity-id",
        required=True,
        type=UUID,
        help="Identity ID.",
    )

    update_parser.add_argument(
        "--rotate-key",
        action="store_true",
        help="Generate a new key pair for the existing identity.",
    )

    status_group = update_parser.add_mutually_exclusive_group()

    status_group.add_argument(
        "--enable",
        dest="is_active",
        action="store_true",
        help="Activate the identity.",
    )

    status_group.add_argument(
        "--disable",
        dest="is_active",
        action="store_false",
        help="Deactivate the identity.",
    )

    update_parser.set_defaults(is_active=None)

    # DELETE
    delete_parser = subparsers.add_parser(
        "delete",
        help="Permanently delete an identity.",
    )

    delete_parser.add_argument(
        "--identity-id",
        required=True,
        type=UUID,
        help="Identity ID.",
    )

    return parser.parse_args()


def print_credentials(credentials) -> None:
    print("\nCredentials generated successfully.")
    print("-----------------------------------")
    print(f"Identity ID: {credentials.id}")
    print(f"Public key:  {credentials.public_key}")
    print(f"Private key: {credentials.private_key}")

    print("\nIMPORTANT:")
    print("Store the private key securely.")
    print("It will not be displayed again.")


def print_identities(identities) -> None:
    if not identities:
        print("No identities found.")
        return

    print("\nUser identities")
    print("=" * 90)

    for identity in identities:
        status = "ACTIVE" if identity.is_active else "INACTIVE"

        print(f"Identity ID: {identity.id}")
        print(f"User ID:     {identity.user_id}")
        print(f"Public key:  {identity.public_key}")
        print(f"Status:      {status}")
        print(f"Created at:  {identity.created_at}")
        print("-" * 90)


async def run(args: argparse.Namespace) -> int:

    credentials = None
    identities = None
    identity = None
    deleted = False

    async with get_async_session() as db:
        async with db.begin():

            repository = PKRepository(db)
            service = PublicKeyService(repository)

            if args.command == "create":
                credentials = await service.create_public_key(
                    user_id=args.user_id,
                )

            elif args.command == "list":
                identities = await service.list_user_identities(
                    user_id=args.user_id,
                )

            elif args.command == "update":

                if not args.rotate_key and args.is_active is None:
                    raise ValueError(
                        "Specify --rotate-key, --enable or --disable."
                    )

                # Rotate key pair on the existing identity.
                if args.rotate_key:
                    credentials = await service.rotate_public_key(
                        identity_id=args.identity_id,
                    )

                    if credentials is None:
                        print(
                            f"Identity {args.identity_id} not found.",
                            file=sys.stderr,
                        )
                        return 1

                # Change activation status independently.
                if args.is_active is not None:
                    identity = await service.set_active(
                        identity_id=args.identity_id,
                        is_active=args.is_active,
                    )

                    if identity is None:
                        print(
                            f"Identity {args.identity_id} not found.",
                            file=sys.stderr,
                        )
                        return 1

            elif args.command == "delete":
                deleted = await service.delete_public_key(
                    identity_id=args.identity_id,
                )

                if not deleted:
                    print(
                        f"Identity {args.identity_id} not found.",
                        file=sys.stderr,
                    )
                    return 1

    # Print only after the transaction commits successfully.
    if args.command == "create":
        print_credentials(credentials)

    elif args.command == "list":
        print_identities(identities)

    elif args.command == "update":

        if credentials is not None:
            print_credentials(credentials)

        if args.is_active is not None:
            status = "ACTIVE" if args.is_active else "INACTIVE"
            print(f"\nIdentity status updated: {status}")

        if credentials is not None or args.is_active is not None:
            print(f"Identity ID: {args.identity_id}")
            print("User ID and identity ID remain unchanged.")

    elif args.command == "delete":
        print(f"\nIdentity {args.identity_id} deleted successfully.")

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
        logger.debug("Identity operation failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
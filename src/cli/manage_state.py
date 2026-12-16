
"""
Usage:

    # Create a state
    python3 -m src.cli.manage_state create \
        --prompt-version-id YOUR_PROMPT_VERSION_UUID \
        --state-schema '{"type":"object","properties":{"customer_name":{"type":"string"}}}'

    # Create using a JSON file
    python3 -m src.cli.manage_state create \
        --prompt-version-id YOUR_PROMPT_VERSION_UUID \
        --state-schema ./schemas/booking-state.json

    # Show a state
    python3 -m src.cli.manage_state show \
        --prompt-version-id YOUR_PROMPT_VERSION_UUID

    # Update a state
    python3 -m src.cli.manage_state update \
        --prompt-version-id YOUR_PROMPT_VERSION_UUID \
        --state-schema '{"type":"object","properties":{"booking_id":{"type":"string"}}}'

    # Delete a state
    python3 -m src.cli.manage_state delete \
        --prompt-version-id YOUR_PROMPT_VERSION_UUID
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
from src.repositories.state_repository import StateRepository
from src.services.state_service import StateService

logger = logging.getLogger(__name__)


def load_json(value: str, argument_name: str) -> dict[str, Any]:
    """
    Load a JSON object from either:
    - An inline JSON string
    - A JSON file path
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
        result = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON for {argument_name}: {exc}"
        ) from exc

    if not isinstance(result, dict):
        raise ValueError(
            f"{argument_name} must contain a JSON object."
        )

    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create, inspect, update or delete prompt states."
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
        help="Create a state for a prompt version.",
    )

    create_parser.add_argument(
        "--prompt-version-id",
        required=True,
        type=UUID,
        help="Prompt version UUID.",
    )

    create_parser.add_argument(
        "--state-schema",
        required=True,
        help="Inline JSON object or path to a JSON file.",
    )

    # SHOW
    show_parser = subparsers.add_parser(
        "show",
        help="Show a prompt version state.",
    )

    show_parser.add_argument(
        "--prompt-version-id",
        required=True,
        type=UUID,
        help="Prompt version UUID.",
    )

    # UPDATE
    update_parser = subparsers.add_parser(
        "update",
        help="Update an existing state.",
    )

    update_parser.add_argument(
        "--prompt-version-id",
        required=True,
        type=UUID,
        help="Prompt version UUID.",
    )

    update_parser.add_argument(
        "--state-schema",
        required=True,
        help="New inline JSON object or path to a JSON file.",
    )

    # DELETE
    delete_parser = subparsers.add_parser(
        "delete",
        help="Delete a prompt version state.",
    )

    delete_parser.add_argument(
        "--prompt-version-id",
        required=True,
        type=UUID,
        help="Prompt version UUID.",
    )

    return parser.parse_args()


def print_state(state: Any) -> None:
    print("\nState information")
    print("-----------------")
    print(f"State ID:         {state.id}")
    print(f"Prompt Version:   {state.prompt_version_id}")
    print(
        "Created at:       "
        f"{state.created_at.isoformat() if state.created_at else 'N/A'}"
    )
    print("\nState schema:")
    print(
        json.dumps(
            state.state_schema,
            indent=4,
            ensure_ascii=False,
        )
    )


async def run(args: argparse.Namespace) -> int:

    async with get_async_session() as db:

        repo = StateRepository(db)
        service = StateService(repo)

        if args.command == "create":

            state_schema = load_json(
                args.state_schema,
                "--state-schema",
            )

            async with db.begin():
                state = await service.create_state(
                    prompt_version_id=args.prompt_version_id,
                    state_schema=state_schema,
                )

            print("\nState created successfully.")
            print_state(state)

        elif args.command == "show":

            state = await service.get_state(
                prompt_version_id=args.prompt_version_id,
            )

            if state is None:
                raise ValueError(
                    f"No state found for prompt version "
                    f"{args.prompt_version_id}."
                )

            print_state(state)

        elif args.command == "update":

            state_schema = load_json(
                args.state_schema,
                "--state-schema",
            )

            async with db.begin():
                state = await service.update_state(
                    prompt_version_id=args.prompt_version_id,
                    state_schema=state_schema,
                )

            print("\nState updated successfully.")
            print_state(state)

        elif args.command == "delete":

            async with db.begin():
                await service.delete_state(
                    prompt_version_id=args.prompt_version_id,
                )

            print("\nState deleted successfully.")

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
        logger.debug("State operation failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

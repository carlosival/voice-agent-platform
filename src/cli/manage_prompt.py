
"""
Usage:

    # Create a prompt with inline content
    python3 -m src.cli.create_prompt create \
        --name "Booking Assistant" \
        --description "AI assistant for managing booking conversations" \
        --content "You are a helpful booking assistant."

    # Create a prompt using a content file and inline schemas
    python3 -m src.cli.create_prompt create \
        --name "Booking Assistant" \
        --description "AI assistant for managing booking conversations" \    
        --content-file ./prompts/booking.txt \
        --input-schema '{"type":"object"}' \
        --output-schema '{"type":"object"}' \
        --strategy conversational \
        --template-engine jinja

    # Create a prompt using content and schema files
    python3 -m src.cli.create_prompt create \
        --name "Booking Assistant" \
        --description "AI assistant for managing booking conversations" \
        --content-file ./prompts/booking.txt \
        --input-schema-file ./schemas/booking_input.json \
        --output-schema-file ./schemas/booking_output.json

    # Mix inline and file inputs
    python3 -m src.cli.create_prompt create \
        --name "Booking Assistant" \
        --description "AI assistant for managing booking conversations" \
        --content "You are a booking assistant." \
        --input-schema-file ./schemas/booking_input.json \
        --output-schema '{"type":"object"}'

    # List prompts
    python3 -m src.cli.create_prompt list

    # Show prompt and its versions
    python3 -m src.cli.create_prompt show \
        --prompt-id PROMPT_UUID

    # Update prompt metadata
    python3 -m src.cli.create_prompt update \
        --prompt-id PROMPT_UUID \
        --name "New Booking Assistant"

    # Create a new immutable version
    python3 -m src.cli.create_prompt new-version \
        --prompt-id PROMPT_UUID \
        --content-file ./prompts/booking_v2.txt \
        --input-schema-file ./schemas/booking_input.json \
        --output-schema-file ./schemas/booking_output.json

    # Delete a prompt
    python3 -m src.cli.create_prompt delete \
        --prompt-id PROMPT_UUID

    # Enable debug logging
    python3 -m src.cli.create_prompt --verbose list
"""

import argparse
import asyncio
import json
import logging
import sys

from pathlib import Path
from typing import Any
from uuid import UUID

from src.clients.postgres_db import get_async_session
from src.persistence.repositories.prompt_repo import PromptRepository
from src.services.prompt.prompt_service import PromptService


logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------
# Input helpers
# ---------------------------------------------------------------------

def load_json(
    value: str | None,
    file_path: Path | None,
    argument_name: str,
) -> dict[str, Any]:
    """Load a JSON object from inline input or a JSON file."""

    if value is not None:
        content = value

    elif file_path is not None:

        if not file_path.is_file():
            raise FileNotFoundError(
                f"{argument_name} file not found: {file_path}"
            )

        try:
            content = file_path.read_text(encoding="utf-8")

        except OSError as exc:
            raise ValueError(
                f"Cannot read {argument_name} file "
                f"'{file_path}': {exc}"
            ) from exc

    else:
        return {}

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


def load_content(
    content: str | None,
    content_file: Path | None,
) -> str:
    """Load prompt content from inline text or a file."""

    if content is not None:
        return content

    if content_file is None:
        raise ValueError(
            "Either --content or --content-file is required."
        )

    if not content_file.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {content_file}"
        )

    try:
        return content_file.read_text(encoding="utf-8")

    except OSError as exc:
        raise ValueError(
            f"Cannot read prompt file '{content_file}': {exc}"
        ) from exc


# ---------------------------------------------------------------------
# Argument helpers
# ---------------------------------------------------------------------

def add_content_arguments(
    parser: argparse.ArgumentParser,
) -> None:

    group = parser.add_mutually_exclusive_group(required=True)

    group.add_argument(
        "--content",
        help="Prompt content as inline text.",
    )

    group.add_argument(
        "--content-file",
        type=Path,
        help="Path to a file containing prompt content.",
    )


def add_schema_arguments(
    parser: argparse.ArgumentParser,
) -> None:

    input_group = parser.add_mutually_exclusive_group()

    input_group.add_argument(
        "--input-schema",
        help="Input JSON schema as inline JSON.",
    )

    input_group.add_argument(
        "--input-schema-file",
        type=Path,
        help="Path to a file containing the input JSON schema.",
    )

    output_group = parser.add_mutually_exclusive_group()

    output_group.add_argument(
        "--output-schema",
        help="Output JSON schema as inline JSON.",
    )

    output_group.add_argument(
        "--output-schema-file",
        type=Path,
        help="Path to a file containing the output JSON schema.",
    )


def add_version_arguments(
    parser: argparse.ArgumentParser,
) -> None:

    add_content_arguments(parser)
    add_schema_arguments(parser)

    parser.add_argument(
        "--template-engine",
        default="jinja",
        help="Template engine (default: jinja).",
    )

    parser.add_argument(
        "--strategy",
        default="conversational",
        help="Prompt strategy (default: conversational).",
    )


# ---------------------------------------------------------------------
# CLI arguments
# ---------------------------------------------------------------------

def parse_args() -> argparse.Namespace:

    parser = argparse.ArgumentParser(
        description="Manage prompts and immutable prompt versions."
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

    # ---------------------------------------------------------
    # CREATE
    # ---------------------------------------------------------

    create_parser = subparsers.add_parser(
        "create",
        help="Create a prompt and its initial version.",
    )

    create_parser.add_argument(
        "--name",
        required=True,
        help="Prompt name.",
    )

    create_parser.add_argument(
    "--description",
    required=True,
    help="Prompt description",
    )

    add_version_arguments(create_parser)

    # ---------------------------------------------------------
    # LIST
    # ---------------------------------------------------------

    subparsers.add_parser(
        "list",
        help="List all prompts.",
    )

    # ---------------------------------------------------------
    # SHOW
    # ---------------------------------------------------------

    show_parser = subparsers.add_parser(
        "show",
        help="Show a prompt and its versions.",
    )

    show_parser.add_argument(
        "--prompt-id",
        required=True,
        type=UUID,
        help="Prompt UUID.",
    )

    # ---------------------------------------------------------
    # UPDATE PROMPT METADATA
    # ---------------------------------------------------------

    update_parser = subparsers.add_parser(
        "update",
        help="Update prompt metadata.",
    )

    update_parser.add_argument(
        "--prompt-id",
        required=True,
        type=UUID,
        help="Prompt UUID.",
    )

    update_parser.add_argument(
        "--name",
        required=True,
        help="New prompt name.",
    )

    # ---------------------------------------------------------
    # NEW VERSION
    # ---------------------------------------------------------

    version_parser = subparsers.add_parser(
        "new-version",
        help="Create a new immutable prompt version.",
    )

    version_parser.add_argument(
        "--prompt-id",
        required=True,
        type=UUID,
        help="Prompt UUID.",
    )

    add_version_arguments(version_parser)

    # ---------------------------------------------------------
    # DELETE
    # ---------------------------------------------------------

    delete_parser = subparsers.add_parser(
        "delete",
        help="Delete a prompt.",
    )

    delete_parser.add_argument(
        "--prompt-id",
        required=True,
        type=UUID,
        help="Prompt UUID.",
    )

    return parser.parse_args()


# ---------------------------------------------------------------------
# Output helpers
# ---------------------------------------------------------------------

def print_prompt(prompt) -> None:

    print(f"Name:       {prompt.name}")
    print(f"Prompt ID:  {prompt.id}")


def print_version(version) -> None:

    print(f"Version:    {version.version}")
    print(f"Version ID: {version.id}")
    print(f"Strategy:   {version.strategy}")
    print(f"Template:   {version.template_engine}")
    print(f"Created:    {version.created_at}")


def print_prompts(prompts) -> None:

    if not prompts:
        print("No prompts found.")
        return

    print("\nRegistered prompts")
    print("=" * 90)

    for prompt in prompts:
        print_prompt(prompt)
        print("-" * 90)


def print_prompt_details(prompt, versions) -> None:

    print("\nPrompt details")
    print("=" * 90)

    print_prompt(prompt)

    print("\nVersions")
    print("-" * 90)

    if not versions:
        print("No versions found.")
        return

    for version in versions:
        print_version(version)
        print("-" * 90)


# ---------------------------------------------------------------------
# Command execution
# ---------------------------------------------------------------------

async def run(args: argparse.Namespace) -> int:

    # ---------------------------------------------------------
    # Read and validate input before opening the transaction.
    # ---------------------------------------------------------

    content = None
    input_schema = None
    output_schema = None

    if args.command in ("create", "new-version"):

        content = load_content(
            args.content,
            args.content_file,
        )

        input_schema = load_json(
            args.input_schema,
            args.input_schema_file,
            "--input-schema",
        )

        output_schema = load_json(
            args.output_schema,
            args.output_schema_file,
            "--output-schema",
        )

    result = None
    versions = None

    # ---------------------------------------------------------
    # Database operations
    # ---------------------------------------------------------

    async with get_async_session() as db:

        async with db.begin():

            repo = PromptRepository(db)
            service = PromptService(repo)

            # -------------------------------------------------
            # CREATE
            # -------------------------------------------------

            if args.command == "create":

                prompt = await service.create_prompt(
                    name=args.name,
                    description=args.description,
                )

                version = await service.create_prompt_version(
                    prompt_id=prompt.id,
                    content=content,
                    input_schema=input_schema,
                    output_schema=output_schema,
                    template_engine=args.template_engine,
                    strategy=args.strategy,
                )

                result = (prompt, version)

            # -------------------------------------------------
            # LIST
            # -------------------------------------------------

            elif args.command == "list":

                result = await service.list_prompts()

            # -------------------------------------------------
            # SHOW
            # -------------------------------------------------

            elif args.command == "show":

                prompt = await service.get_prompt(
                    prompt_id=args.prompt_id,
                )

                if prompt is None:
                    print(
                        f"Prompt {args.prompt_id} not found.",
                        file=sys.stderr,
                    )
                    return 1

                versions = await service.get_versions(
                    prompt_id=args.prompt_id,
                )

                result = prompt

            # -------------------------------------------------
            # UPDATE
            # -------------------------------------------------

            elif args.command == "update":

                result = await service.update_prompt(
                    prompt_id=args.prompt_id,
                    updates={
                        "name": args.name,
                    },
                )

            # -------------------------------------------------
            # NEW VERSION
            # -------------------------------------------------

            elif args.command == "new-version":

                result = await service.create_prompt_version(
                    prompt_id=args.prompt_id,
                    content=content,
                    input_schema=input_schema,
                    output_schema=output_schema,
                    template_engine=args.template_engine,
                    strategy=args.strategy,
                )

            # -------------------------------------------------
            # DELETE
            # -------------------------------------------------

            elif args.command == "delete":

                result = await service.delete_prompt(
                    prompt_id=args.prompt_id,
                )

    # ---------------------------------------------------------
    # Print only after the transaction commits.
    # ---------------------------------------------------------

    if args.command == "create":

        prompt, version = result

        print("\nPrompt created successfully.")
        print("=" * 90)

        print_prompt(prompt)
        print()
        print_version(version)

    elif args.command == "list":

        print_prompts(result)

    elif args.command == "show":

        print_prompt_details(result, versions)

    elif args.command == "update":

        if result is None:
            print(
                f"Prompt {args.prompt_id} not found.",
                file=sys.stderr,
            )
            return 1

        print("\nPrompt updated successfully.")
        print_prompt(result)

    elif args.command == "new-version":

        print("\nNew prompt version created successfully.")
        print(f"Prompt ID: {args.prompt_id}")
        print_version(result)

    elif args.command == "delete":

        if not result:
            print(
                f"Prompt {args.prompt_id} not found.",
                file=sys.stderr,
            )
            return 1

        print(f"\nPrompt {args.prompt_id} deleted successfully.")

    return 0


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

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
            "Prompt operation failed",
            exc_info=True,
        )

        print(f"Error: {exc}", file=sys.stderr)

        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))

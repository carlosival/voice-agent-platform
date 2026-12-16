'''
    Usage:
    python3 -m src.cli.create_prompt \
        --name "Booking Assistant" \
        --content-file ./prompts/booking.txt \
        --input-schema '{"type":"object"}' \
        --output-schema '{"type":"object"}' \
        --strategy conversational \
        --template-engine jinja

    python3 -m src.cli.create_prompt \
        --name "Booking Assistant" \
        --content "You are a helpful booking assistant."
'''


import argparse
import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Any

from src.clients.database import get_async_session
from src.repositories.prompt_repository import PromptRepository
from src.services.prompt_service import PromptService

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

def parse_json(value: str, argument_name: str) -> dict[str, Any]:
    try:
        result = json.loads(value)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid JSON for {argument_name}: {exc}"
        ) from exc

    if not isinstance(result, dict):
        raise argparse.ArgumentTypeError(
            f"{argument_name} must be a JSON object."
        )

    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Create a prompt and its initial version."
    )

    parser.add_argument("--name", required=True, help="Prompt name.")

    content_group = parser.add_mutually_exclusive_group(required=True)

    content_group.add_argument(
        "--content",
        help="Prompt content.",
    )

    content_group.add_argument(
        "--content-file",
        type=Path,
        help="Path to a file containing prompt content.",
    )

    parser.add_argument("--input-schema", default="{}")
    parser.add_argument("--output-schema", default="{}")

    parser.add_argument(
        "--template-engine",
        default="jinja",
    )

    parser.add_argument(
        "--strategy",
        default="conversational",
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
    )

    return parser.parse_args()


def load_content(value: str) -> str:
    """
    Load prompt content from either:
    - An inline string
    - A text file path
    """

    path = Path(value)

    if path.is_file():
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(
                f"Cannot read prompt file '{path}': {exc}"
            ) from exc

    return value

def get_content(args: argparse.Namespace) -> str:
    if args.content is not None:
        return args.content

    if not args.content_file.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {args.content_file}"
        )

    return args.content_file.read_text(encoding="utf-8")


async def run(args: argparse.Namespace) -> int:

    content = load_content(args.content)

    input_schema = load_json(
        args.input_schema,
        "--input-schema",
    )

    output_schema = load_json(
        args.output_schema,
        "--output-schema",
    )

    async with get_async_session() as db:
        async with db.begin():

            repo = PromptRepository(db)
            service = PromptService(repo)

            # Create Prompt
            prompt = await service.create_prompt(
                name=args.name,
            )

            # Create initial PromptVersion
            version = await service.create_prompt_version(
                prompt_id=prompt.id,
                content=content,
                input_schema=input_schema,
                output_schema=output_schema,
                template_engine=args.template_engine,
                strategy=args.strategy,
            )

    print("\nPrompt created successfully.")
    print(f"Name:       {prompt.name}")
    print(f"Prompt ID:  {prompt.id}")
    print(f"Version:    {version.version}")
    print(f"Version ID: {version.id}")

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
        logger.debug("Prompt creation failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
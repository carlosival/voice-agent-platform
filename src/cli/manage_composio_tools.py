"""
Usage:

    # Register all tools from a Composio toolkit without binding them
    python3 -m src.cli.manage_composio_tools register-toolkit \
        --toolkit gmail

    # Register a toolkit with a custom limit
    python3 -m src.cli.manage_composio_tools register-toolkit \
        --toolkit googlecalendar \
        --limit 50

    # Register individual Composio tools without binding them
    python3 -m src.cli.manage_composio_tools register-tools \
        --tools GMAIL_SEND_EMAIL GMAIL_FETCH_EMAILS

    # Register multiple Google Calendar tools
    python3 -m src.cli.manage_composio_tools register-tools \
        --tools GOOGLECALENDAR_CREATE_EVENT GOOGLECALENDAR_FIND_EVENT

    # Search the Composio catalog
    python3 -m src.cli.manage_composio_tools search \
        --query "send emails"

    # Search within a specific toolkit
    python3 -m src.cli.manage_composio_tools search \
        --query "create calendar event" \
        --toolkit googlecalendar

    # Search with a custom result limit
    python3 -m src.cli.manage_composio_tools search \
        --query "search files" \
        --limit 10

    # Search and register all matching tools
    python3 -m src.cli.manage_composio_tools search \
        --query "send emails" \
        --register

    # Search within a toolkit and register matching tools
    python3 -m src.cli.manage_composio_tools search \
        --query "create event" \
        --toolkit googlecalendar \
        --limit 10 \
        --register

    # Register and bind all tools from a toolkit to an agent
    python3 -m src.cli.manage_composio_tools bind-toolkit \
        --agent-id AGENT_UUID \
        --toolkit gmail

    # Register and bind a toolkit with a custom limit
    python3 -m src.cli.manage_composio_tools bind-toolkit \
        --agent-id AGENT_UUID \
        --toolkit googlecalendar \
        --limit 50

    # Register and bind individual tools to an agent
    python3 -m src.cli.manage_composio_tools bind-tools \
        --agent-id AGENT_UUID \
        --tools GMAIL_SEND_EMAIL GMAIL_FETCH_EMAILS

    # Register and bind multiple Google Calendar tools to an agent
    python3 -m src.cli.manage_composio_tools bind-tools \
        --agent-id AGENT_UUID \
        --tools GOOGLECALENDAR_CREATE_EVENT GOOGLECALENDAR_FIND_EVENT

    # Enable verbose logging when registering a toolkit
    python3 -m src.cli.manage_composio_tools \
        --verbose \
        register-toolkit \
        --toolkit gmail

    # Enable verbose logging when searching the catalog
    python3 -m src.cli.manage_composio_tools \
        --verbose \
        search \
        --query "send emails" \
        --limit 20

    # Enable verbose logging when binding tools to an agent
    python3 -m src.cli.manage_composio_tools \
        --verbose \
        bind-tools \
        --agent-id AGENT_UUID \
        --tools GMAIL_SEND_EMAIL GMAIL_FETCH_EMAILS
"""



import argparse
import asyncio
import logging
import sys
from uuid import UUID

from src.clients.composio import (
    get_composio_client,
    close_composio_client,
)
from src.services.tool.composio_catalog import ComposioCatalog
from src.clients.postgres_db import get_async_session
from src.persistence.repositories.tool_repo import ToolRepository
from src.services.tool.tool_service import ToolService


logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Register and bind Composio tools."
    )

    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # Register toolkit
    register_toolkit = subparsers.add_parser(
        "register-toolkit",
        help="Register toolkit tools without binding them.",
    )
    register_toolkit.add_argument("--toolkit", required=True)
    register_toolkit.add_argument("--limit", type=int, default=1000)

    # Register individual tools
    register_tools = subparsers.add_parser(
        "register-tools",
        help="Register individual tools without binding them.",
    )
    register_tools.add_argument(
        "--tools",
        nargs="+",
        required=True,
    )

    # Search catalog
    search = subparsers.add_parser(
        "search",
        help="Search the Composio catalog.",
    )
    search.add_argument("--query", required=True)
    search.add_argument("--toolkit")
    search.add_argument("--limit", type=int, default=20)
    search.add_argument(
        "--register",
        action="store_true",
        help="Register all search results.",
    )

    # Bind toolkit
    bind_toolkit = subparsers.add_parser(
        "bind-toolkit",
        help="Register and bind toolkit tools to an agent.",
    )
    bind_toolkit.add_argument("--agent-id", type=UUID, required=True)
    bind_toolkit.add_argument("--toolkit", required=True)
    bind_toolkit.add_argument("--limit", type=int, default=1000)

    # Bind individual tools
    # Bind existing database tools by UUID
    bind_tools = subparsers.add_parser(
        "bind-tools",
        help="Bind existing database tools to an agent by UUID.",
    )

    bind_tools.add_argument(
        "--agent-id",
        type=UUID,
        required=True,
    )

    bind_tools.add_argument(
        "--tool-id",
        type=UUID,
        nargs="+",
        required=True,
    )

    return parser.parse_args()


async def fetch_tools(args, catalog: ComposioCatalog):
    if args.command in ("register-toolkit", "bind-toolkit"):
        if args.limit < 1:
            raise ValueError("--limit must be greater than zero")

        toolkit = args.toolkit.lower()

        tools = await catalog.get_toolkit_tools(
            toolkit_slug=toolkit,
            limit=args.limit,
        )

        return tools, toolkit

    if args.command == "register-tools":
        tools = await catalog.get_tools(args.tools)
        return tools, None

    if args.command == "search":
        if args.limit < 1:
            raise ValueError("--limit must be greater than zero")

        tools = await catalog.search_tools(
            query=args.query,
            toolkit_slug=args.toolkit,
            limit=args.limit,
        )

        return tools, args.toolkit

    raise ValueError(f"Unsupported command: {args.command}")


def print_tools(tools):
    print(f"\nFound {len(tools)} tools:\n")

    for index, tool in enumerate(tools, start=1):
        print(f"{index}. {tool.slug}")
        print(f"   Description: {tool.description or 'N/A'}")


async def run(args) -> int:
    client = None

    try:
        # Binding by database UUID does not require Composio.
        if args.command == "bind-tools":

            async with get_async_session() as db:
                async with db.begin():
                    repository = ToolRepository(db)
                    service = ToolService(repository)

                    associations = await service.bind_tools(
                        agent_id=args.agent_id,
                        tool_ids=args.tool_id,
                    )

                    print(
                        f"\nSuccessfully processed "
                        f"{len(associations)} agent-tool associations."
                    )

                    for association in associations:
                        print(
                            f"  Tool ID: {association.tool_id} "
                            f"| Association ID: {association.id}"
                        )

            return 0

        # All other commands require Composio.
        client = await get_composio_client()
        catalog = ComposioCatalog(client)

        composio_tools, toolkit_slug = await fetch_tools(
            args,
            catalog,
        )

        if not composio_tools:
            print("No Composio tools found.")
            return 0

        print_tools(composio_tools)

        if args.command == "search" and not args.register:
            return 0

        async with get_async_session() as db:
            async with db.begin():
                repository = ToolRepository(db)
                service = ToolService(repository)

                if args.command in (
                    "register-toolkit",
                    "register-tools",
                    "search",
                ):
                    registered = await service.register_composio_tools(
                        composio_tools=composio_tools,
                        toolkit_slug=toolkit_slug,
                    )

                    print(
                        f"\nSuccessfully registered "
                        f"{len(registered)} tools."
                    )

                    for tool in registered:
                        print(f"  {tool.name} | {tool.id}")

                elif args.command == "bind-toolkit":
                    associations = await service.bind_composio_tools(
                        agent_id=args.agent_id,
                        composio_tools=composio_tools,
                        toolkit_slug=toolkit_slug,
                    )

                    print(
                        f"\nSuccessfully processed "
                        f"{len(associations)} agent-tool associations."
                    )

                    for association in associations:
                        print(
                            f"  Tool ID: {association.tool_id} "
                            f"| Association ID: {association.id}"
                        )

        return 0

    finally:
        if client is not None:
            await close_composio_client()


async def main() -> int:
    args = parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        return await run(args)

    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130

    except Exception as exc:
        logger.exception("Unable to manage Composio tools")
        print(f"Error: {exc}", file=sys.stderr)
        return 1



if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
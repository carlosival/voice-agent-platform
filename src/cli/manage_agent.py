"""
Usage:

    # Create an agent
    python3 -m src.cli.manage_agent create \
        --name "Customer Support" \
        --prompt-version-id PROMPT_VERSION_UUID

    # Create an agent with a custom strategy
    python3 -m src.cli.manage_agent create \
        --name "Sales Assistant" \
        --prompt-version-id PROMPT_VERSION_UUID \
        --strategy conversational

    # Create an agent with models configuration
    python3 -m src.cli.manage_agent create \
        --name "Voice Assistant" \
        --prompt-version-id PROMPT_VERSION_UUID \
        --models '{"llm":{"provider":"groq","model":"openai/gpt-oss-120b"}}'

    # Create an agent using a models configuration file
    python3 -m src.cli.manage_agent create \
        --name "Voice Assistant" \
        --prompt-version-id PROMPT_VERSION_UUID \
        --models-file config/models.json

    # List all agents
    python3 -m src.cli.manage_agent list

    # Show an agent
    python3 -m src.cli.manage_agent show \
        --agent-id AGENT_UUID

    # Show an agent including tools and user associations
    python3 -m src.cli.manage_agent show \
        --agent-id AGENT_UUID \
        --with-relationships

    # Update the agent name
    python3 -m src.cli.manage_agent update \
        --agent-id AGENT_UUID \
        --name "New Agent Name"

    # Update the agent execution strategy
    python3 -m src.cli.manage_agent update \
        --agent-id AGENT_UUID \
        --strategy conversational

    # Update the agent models configuration
    python3 -m src.cli.manage_agent update \
        --agent-id AGENT_UUID \
        --models '{"llm":{"provider":"groq","model":"openai/gpt-oss-120b"}}'

    # Update models using a configuration file
    python3 -m src.cli.manage_agent update \
        --agent-id AGENT_UUID \
        --models-file config/models.json

    # Change the prompt version used by the agent
    python3 -m src.cli.manage_agent update \
        --agent-id AGENT_UUID \
        --prompt-version-id NEW_PROMPT_VERSION_UUID

    # Update multiple agent properties in one operation
    python3 -m src.cli.manage_agent update \
        --agent-id AGENT_UUID \
        --name "Sales Assistant" \
        --strategy conversational \
        --prompt-version-id NEW_PROMPT_VERSION_UUID \
        --models-file config/models.json

    # Delete an agent
    python3 -m src.cli.manage_agent delete \
        --agent-id AGENT_UUID
"""



import argparse
import asyncio
import json
import sys
import uuid

from pathlib import Path
from typing import Optional

from src.clients.postgres_db import get_async_session
from src.persistence.repositories import AgentRepository
from src.services.agent.agent_service import AgentService


def parse_json(value: str) -> dict:
    """Parse inline JSON or read JSON from a file."""

    path = Path(value)

    if path.is_file():
        with path.open("r", encoding="utf-8") as file:
            data = json.load(file)
    else:
        data = json.loads(value)

    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object.")

    return data


def print_agent(agent, detailed: bool = False):
    print(f"\nID:               {agent.id}")
    print(f"Name:             {agent.name}")
    print(f"Strategy:         {agent.strategy}")
    print(f"Prompt Version:   {agent.prompt_version_id}")
    print(f"Models:           {json.dumps(agent.models, indent=2)}")
    print(f"Created At:       {agent.created_at}")

    if detailed:
        print(f"Agent Tools:      {len(agent.agent_tools)}")
        print(f"User Associations:{len(agent.user_associations)}")

    print("-" * 60)


# ---------------------------------------------------------
# Commands
# ---------------------------------------------------------

async def create_agent(args):

    models = {}

    if args.models:
        models = parse_json(args.models)
    elif args.models_file:
        models = parse_json(args.models_file)

    async with get_async_session() as db:
        async with db.begin():

            repo = AgentRepository(db)
            service = AgentService(repo)

            agent = await service.create_agent(
                name=args.name,
                prompt_version_id=uuid.UUID(args.prompt_version_id),
                strategy=args.strategy,
                models=models,
            )

            print("\nAgent created successfully.")
            print_agent(agent)


async def list_agents(args):

    async with get_async_session() as db:
        repo = AgentRepository(db)
        service = AgentService(repo)

        agents = await service.list_agents()

        if not agents:
            print("No agents found.")
            return

        for agent in agents:
            print_agent(agent)


async def show_agent(args):

    async with get_async_session() as db:
        repo = AgentRepository(db)
        service = AgentService(repo)

        agent = await service.get_agent(
            uuid.UUID(args.agent_id),
            with_relationships=args.with_relationships,
        )

        if agent is None:
            print("Agent not found.")
            return

        print_agent(
            agent,
            detailed=args.with_relationships,
        )


async def update_agent(args):

    updates = {}

    if args.name is not None:
        updates["name"] = args.name

    if args.strategy is not None:
        updates["strategy"] = args.strategy

    if args.prompt_version_id is not None:
        updates["prompt_version_id"] = uuid.UUID(
            args.prompt_version_id
        )

    if args.models is not None:
        updates["models"] = parse_json(args.models)

    if args.models_file is not None:
        updates["models"] = parse_json(args.models_file)

    if not updates:
        raise ValueError("Provide at least one field to update.")

    async with get_async_session() as db:
        async with db.begin():

            repo = AgentRepository(db)
            service = AgentService(repo)

            agent = await service.update_agent(
                agent_id=uuid.UUID(args.agent_id),
                updates=updates,
            )

            print("\nAgent updated successfully.")
            print_agent(agent)


async def delete_agent(args):

    async with get_async_session() as db:
        async with db.begin():

            repo = AgentRepository(db)
            service = AgentService(repo)

            deleted = await service.delete_agent(
                uuid.UUID(args.agent_id)
            )

            if deleted:
                print(f"Agent {args.agent_id} deleted successfully.")
            else:
                print(f"Agent {args.agent_id} not found.")


# ---------------------------------------------------------
# Argument parser
# ---------------------------------------------------------

def build_parser():

    parser = argparse.ArgumentParser(
        description="Manage AI agents."
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # CREATE
    create_parser = subparsers.add_parser(
        "create",
        help="Create a new agent.",
    )

    create_parser.add_argument(
        "--name",
        required=True,
        help="Agent name.",
    )

    create_parser.add_argument(
        "--prompt-version-id",
        required=True,
        help="Existing prompt version UUID.",
    )

    create_parser.add_argument(
        "--strategy",
        default="conversational",
        help="Agent execution strategy.",
    )

    create_parser.add_argument(
        "--models",
        help="Models configuration as inline JSON.",
    )

    create_parser.add_argument(
        "--models-file",
        help="Path to models JSON configuration.",
    )

    # LIST
    subparsers.add_parser(
        "list",
        help="List all agents.",
    )

    # SHOW
    show_parser = subparsers.add_parser(
        "show",
        help="Show agent details.",
    )

    show_parser.add_argument(
        "--agent-id",
        required=True,
        help="Agent UUID.",
    )

    show_parser.add_argument(
        "--with-relationships",
        action="store_true",
        help="Include agent tools and user associations.",
    )

    # UPDATE
    update_parser = subparsers.add_parser(
        "update",
        help="Update an agent.",
    )

    update_parser.add_argument(
        "--agent-id",
        required=True,
        help="Agent UUID.",
    )

    update_parser.add_argument(
        "--name",
        help="New agent name.",
    )

    update_parser.add_argument(
        "--strategy",
        help="New execution strategy.",
    )

    update_parser.add_argument(
        "--prompt-version-id",
        help="New prompt version UUID.",
    )

    update_parser.add_argument(
        "--models",
        help="Models configuration as inline JSON.",
    )

    update_parser.add_argument(
        "--models-file",
        help="Path to models JSON configuration.",
    )

    # DELETE
    delete_parser = subparsers.add_parser(
        "delete",
        help="Delete an agent.",
    )

    delete_parser.add_argument(
        "--agent-id",
        required=True,
        help="Agent UUID.",
    )

    return parser


async def async_main(args):

    commands = {
        "create": create_agent,
        "list": list_agents,
        "show": show_agent,
        "update": update_agent,
        "delete": delete_agent,
    }

    await commands[args.command](args)


def main():

    parser = build_parser()
    args = parser.parse_args()

    try:
        asyncio.run(async_main(args))

    except (ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

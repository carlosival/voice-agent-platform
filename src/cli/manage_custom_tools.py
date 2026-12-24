"""
Usage:
    # Register a single custom tool
    python3 -m src.cli.manage_custom_tools register-tools \
        --name get_weather \
        --description "Get current weather information" \
        --input-schema-file ./schemas/weather_input.json \
        --output-schema-file ./schemas/weather_output.json \
        --meta-data-file ./schemas/weather_metadata.json

    # Register multiple tools from a JSON file
    python3 -m src.cli.manage_custom_tools register-tools \
        --tools-file ./tools.json

    # Register using inline JSON
    python3 -m src.cli.manage_custom_tools register-tools \
        --name get_weather \
        --description "Get current weather information" \
        --input-schema '{"type":"object","properties":{"city":{"type":"string"}},"required":["city"]}' \
        --meta-data '{"provider":"custom","slug":"get_weather","executor":"local","config":{"type":"object","properties":{"api_key":{"type":"string"}},"required":["api_key"]}}'

    # Bind one tool by database ID
    python3 -m src.cli.manage_custom_tools bind-tools \
        --agent_id AGENT_UUID \
        --tool_id TOOL_UUID

    # Bind multiple tools by database IDs
    python3 -m src.cli.manage_custom_tools bind-tools \
        --agent_id AGENT_UUID \
        --tool_id TOOL_UUID_1 TOOL_UUID_2 TOOL_UUID_3

    # Bind tools with individual configurations
    python3 -m src.cli.manage_custom_tools bind-tools \
        --agent_id AGENT_UUID \
        --tool_id TOOL_UUID_1 TOOL_UUID_2 \
        --binding-file ./bindings.json

    # Bind tools using inline JSON
    python3 -m src.cli.manage_custom_tools bind-tools \
        --agent_id AGENT_UUID \
        --tool_id TOOL_UUID \
        --binding '{"YOUR_TOOL_UUID":{"provider":"composio","slug":"GOOGLECALENDAR_CREATE_EVENT","config":{"connected_account_id":"YOUR_CONNECTED_ACCOUNT_ID"}}}'

    # Register tools and bind existing tools in one transaction
    python3 -m src.cli.manage_custom_tools register-and-bind \
    --tools-file ./tools.json \
    --agent_id AGENT_UUID

Binding file format (bindings.json):
    {
        "TOOL_UUID_1": {
            "api_key": "YOUR_API_KEY",
            "units": "metric"
        },
        "TOOL_UUID_2": {
            "timeout": 30
        }
    }

Notes:
    - --agent_id and --tool_id are required for binding commands.
    - --tool_id accepts one or multiple tool UUIDs.
    - --binding and --binding-file are optional and mutually exclusive.
    - Binding configurations are keyed by tool UUID.
    - Tools are retrieved exclusively by their database IDs.
    - If no binding config is supplied, config defaults to {}.
    - Configurations are validated against Tool.meta_data["config"].
    - Registration and binding execute within a database transaction.
"""

import argparse
import asyncio
import json
import logging
import sys
import uuid

from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, SchemaError

from src.clients.postgres_db import get_async_session
from src.persistence.models import Tool, AgentToolAssociation
from src.persistence.repositories import ToolRepository
from src.persistence.repositories import AgentRepository
from src.services.tool.tool_service import ToolService


logger = logging.getLogger(__name__)


# ============================================================
# JSON utilities
# ============================================================

def read_json(
    value: str | None,
    file_path: Path | None,
    argument_name: str,
    required: bool = False,
) -> Any:
    if value is not None and file_path is not None:
        raise ValueError(
            f"Use either {argument_name} or its file argument, not both."
        )

    if value is None and file_path is None:
        if required:
            raise ValueError(f"{argument_name} is required.")
        return None

    try:
        if file_path is not None:
            if not file_path.is_file():
                raise ValueError(f"File does not exist: {file_path}")

            content = file_path.read_text(encoding="utf-8")
        else:
            content = value

        return json.loads(content)

    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON for {argument_name}: {exc}"
        ) from exc


def read_json_object(
    value: str | None,
    file_path: Path | None,
    argument_name: str,
    required: bool = False,
) -> dict | None:
    result = read_json(
        value=value,
        file_path=file_path,
        argument_name=argument_name,
        required=required,
    )

    if result is None:
        return None

    if not isinstance(result, dict):
        raise ValueError(
            f"{argument_name} must contain a JSON object."
        )

    return result


# ============================================================
# Tool registration validation
# ============================================================

def validate_tool_definition(
    definition: dict,
    index: int = 0,
) -> dict:
    if not isinstance(definition, dict):
        raise ValueError(
            f"Tool definition at index {index} must be an object."
        )

    name = definition.get("name")
    description = definition.get("description")
    input_schema = definition.get("input_schema")
    output_schema = definition.get("output_schema") or {}

    # Accept both metadata spellings.
    meta_data = (
        definition.get("meta_data")
        or definition.get("metadata")
        or {}
    )

    if not isinstance(name, str) or not name.strip():
        raise ValueError(
            f"Tool at index {index}: name is required."
        )

    name = name.strip()

    if len(name) > 100:
        raise ValueError(
            f"Tool '{name}': name cannot exceed 100 characters."
        )

    if not isinstance(description, str) or not description.strip():
        raise ValueError(
            f"Tool '{name}': description is required."
        )

    if not isinstance(input_schema, dict):
        raise ValueError(
            f"Tool '{name}': input_schema must be an object."
        )

    if input_schema.get("type") != "object":
        raise ValueError(
            f"Tool '{name}': input_schema must have type='object'."
        )

    if not isinstance(output_schema, dict):
        raise ValueError(
            f"Tool '{name}': output_schema must be an object."
        )

    if not isinstance(meta_data, dict):
        raise ValueError(
            f"Tool '{name}': meta_data must be an object."
        )

    provider = meta_data.get("provider")
    slug = meta_data.get("slug")

    if not isinstance(provider, str) or not provider.strip():
        raise ValueError(
            f"Tool '{name}': meta_data.provider is required."
        )

    if not isinstance(slug, str) or not slug.strip():
        raise ValueError(
            f"Tool '{name}': meta_data.slug is required."
        )

    config_schema = meta_data.get("config")

    if config_schema is not None:
        if not isinstance(config_schema, dict):
            raise ValueError(
                f"Tool '{name}': meta_data.config must be a JSON Schema object."
            )

        try:
            Draft202012Validator.check_schema(config_schema)
        except SchemaError as exc:
            raise ValueError(
                f"Tool '{name}': invalid config schema: {exc.message}"
            ) from exc

    # Normalize metadata to the model's `meta_data` attribute.
    return {
        "name": name,
        "description": description.strip(),
        "input_schema": input_schema,
        "output_schema": output_schema,
        "meta_data": meta_data,
    }


def load_independent_tool(args: argparse.Namespace) -> dict:
    input_schema = read_json_object(
        args.input_schema,
        args.input_schema_file,
        "--input-schema",
        required=True,
    )

    output_schema = read_json_object(
        args.output_schema,
        args.output_schema_file,
        "--output-schema",
    )

    meta_data = read_json_object(
        args.meta_data,
        args.meta_data_file,
        "--meta-data",
        required=True,
    )

    return validate_tool_definition({
        "name": args.name,
        "description": args.description,
        "input_schema": input_schema,
        "output_schema": output_schema or {},
        "meta_data": meta_data or {},
    })


def load_bulk_tools(
    tools_json: str | None,
    tools_file: Path | None,
) -> list[dict]:
    definitions = read_json(
        tools_json,
        tools_file,
        "--tools",
        required=True,
    )

    if not isinstance(definitions, list):
        raise ValueError(
            "Bulk tool registration must contain a JSON array."
        )

    if not definitions:
        raise ValueError("The tools array cannot be empty.")

    validated = [
        validate_tool_definition(definition, index)
        for index, definition in enumerate(definitions)
    ]

    names = [item["name"] for item in validated]

    if len(names) != len(set(names)):
        raise ValueError(
            "Bulk registration contains duplicate tool names."
        )

    provider_slugs = [
        (
            item["meta_data"]["provider"],
            item["meta_data"]["slug"],
        )
        for item in validated
    ]

    if len(provider_slugs) != len(set(provider_slugs)):
        raise ValueError(
            "Bulk registration contains duplicate provider/slug combinations."
        )

    return validated


def load_registration_tools(args: argparse.Namespace) -> list[dict]:
    bulk_mode = (
        args.tools is not None
        or args.tools_file is not None
    )

    independent_mode = any([
        args.name is not None,
        args.description is not None,
        args.input_schema is not None,
        args.input_schema_file is not None,
        args.output_schema is not None,
        args.output_schema_file is not None,
        args.meta_data is not None,
        args.meta_data_file is not None,
    ])

    if bulk_mode and independent_mode:
        raise ValueError(
            "Use either --tools/--tools-file or individual tool arguments."
        )

    if bulk_mode:
        return load_bulk_tools(args.tools, args.tools_file)

    if independent_mode:
        if not args.name or not args.description:
            raise ValueError(
                "--name and --description are required."
            )

        return [load_independent_tool(args)]

    raise ValueError(
        "Provide either --tools/--tools-file or individual tool arguments."
    )


# ============================================================
# Binding configuration
# ============================================================

def load_binding_configs(
    binding_json: str | None,
    binding_file: Path | None,
    key_type: str,
) -> dict[str, dict]:
    """
    Load optional binding configurations.

    key_type:
        "uuid" - keys are existing Tool database UUIDs.
        "name" - keys are tool names for register-and-bind.
    """

    definitions = read_json(
        binding_json,
        binding_file,
        "--binding",
        required=False,
    )

    if definitions is None:
        return {}

    if not isinstance(definitions, dict):
        raise ValueError(
            "Binding must contain a JSON object."
        )

    configs: dict[str, dict] = {}

    for key, config in definitions.items():
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Binding keys must be non-empty strings.")

        if key_type == "uuid":
            try:
                normalized_key = str(uuid.UUID(key))
            except ValueError as exc:
                raise ValueError(
                    f"Invalid tool UUID in binding: {key}"
                ) from exc
        else:
            normalized_key = key.strip()

        if not isinstance(config, dict):
            raise ValueError(
                f"Config for '{key}' must be a JSON object."
            )

        if normalized_key in configs:
            raise ValueError(
                f"Duplicate binding configuration for '{key}'."
            )

        configs[normalized_key] = config

    return configs


# ============================================================
# Tool config validation
# ============================================================

def validate_tool_config(
    tool: Tool,
    config: dict,
) -> None:
    metadata = tool.meta_data or {}
    config_schema = metadata.get("config")

    if config_schema is None:
        if config:
            raise ValueError(
                f"Tool '{tool.name}' does not define a config schema, "
                "but a non-empty config was provided."
            )
        return

    if not isinstance(config_schema, dict):
        raise ValueError(
            f"Tool '{tool.name}' has an invalid config schema."
        )

    try:
        Draft202012Validator.check_schema(config_schema)
    except SchemaError as exc:
        raise ValueError(
            f"Tool '{tool.name}' has an invalid config schema: {exc.message}"
        ) from exc

    validator = Draft202012Validator(config_schema)

    errors = sorted(
        validator.iter_errors(config),
        key=lambda error: list(error.absolute_path),
    )

    if errors:
        details = []

        for error in errors:
            path = ".".join(
                str(part) for part in error.absolute_path
            ) or "<root>"

            details.append(f"{path}: {error.message}")

        raise ValueError(
            f"Invalid config for tool '{tool.name}': "
            + "; ".join(details)
        )


# ============================================================
# Agent validation
# ============================================================

async def validate_agent(
    agent_repository: AgentRepository,
    agent_id: uuid.UUID,
) -> None:
    agent = await agent_repository.get_agent(agent_id)

    if agent is None:
        raise ValueError(
            f"Agent '{agent_id}' does not exist."
        )


# ============================================================
# Tool registration
# ============================================================

async def register_tools(
    service: ToolService,
    definitions: list[dict],
) -> list[Tool]:
    """Register tools globally, without binding them to an agent."""

    return await service.register_custom_tools(definitions)


# ============================================================
# Bind existing tools exclusively by database ID
# ============================================================

async def bind_tools_by_ids(
    service: ToolService,
    tool_repository: ToolRepository,
    agent_repository: AgentRepository,
    agent_id: uuid.UUID,
    tool_ids: list[uuid.UUID],
    binding_configs: dict[str, dict] | None = None,
) -> list[AgentToolAssociation]:

    await validate_agent(agent_repository, agent_id)

    if not tool_ids:
        raise ValueError("--tool_id must contain at least one UUID.")

    if len(tool_ids) != len(set(tool_ids)):
        raise ValueError("Duplicate tool IDs were provided.")

    binding_configs = binding_configs or {}

    requested_ids = {
        str(tool_id) for tool_id in tool_ids
    }

    unknown_ids = set(binding_configs) - requested_ids

    if unknown_ids:
        raise ValueError(
            "Binding contains tool IDs not included in --tool_id: "
            + ", ".join(sorted(unknown_ids))
        )

    associations: list[AgentToolAssociation] = []

    for tool_id in tool_ids:
        # Database ID is the only tool retrieval mechanism.
        tool = await tool_repository.get_tool_by_id(tool_id)

        if tool is None:
            raise ValueError(
                f"Tool '{tool_id}' does not exist."
            )

        config = binding_configs.get(str(tool_id), {})

        validate_tool_config(tool, config)

        association = await service.bind_agent_tool(
            agent_id=agent_id,
            tool=tool,
            config=config,
            enable=True,
        )

        associations.append(association)

        logger.info(
            "Bound tool '%s' (%s) to agent '%s'.",
            tool.name,
            tool.id,
            agent_id,
        )

    return associations


# ============================================================
# Register and bind
# ============================================================

async def bind_registered_tools(
    service: ToolService,
    agent_repository: AgentRepository,
    agent_id: uuid.UUID,
    tools: list[Tool],
    binding_configs: dict[str, dict] | None = None,
) -> list[AgentToolAssociation]:
    """
    Bind the exact Tool records returned by registration.

    Binding configuration keys are tool names because these tools'
    database IDs may not be known before registration.
    """

    await validate_agent(agent_repository, agent_id)

    binding_configs = binding_configs or {}

    registered_names = {
        tool.name for tool in tools
    }

    unknown_names = set(binding_configs) - registered_names

    if unknown_names:
        raise ValueError(
            "Binding contains unknown tool names: "
            + ", ".join(sorted(unknown_names))
        )

    associations: list[AgentToolAssociation] = []

    for tool in tools:
        config = binding_configs.get(tool.name, {})

        validate_tool_config(tool, config)

        association = await service.bind_agent_tool(
            agent_id=agent_id,
            tool=tool,
            config=config,
            enable=True,
        )

        associations.append(association)

        logger.info(
            "Bound tool '%s' (%s) to agent '%s'.",
            tool.name,
            tool.id,
            agent_id,
        )

    return associations


# ============================================================
# CLI argument definitions
# ============================================================

def add_registration_arguments(
    parser: argparse.ArgumentParser,
) -> None:
    # Bulk registration
    parser.add_argument(
        "--tools",
        type=str,
        help="Inline JSON array containing tool definitions.",
    )

    parser.add_argument(
        "--tools-file",
        type=Path,
        help="JSON file containing tool definitions.",
    )

    # Individual registration
    parser.add_argument("--name", type=str)
    parser.add_argument("--description", type=str)

    parser.add_argument(
        "--input-schema",
        type=str,
    )

    parser.add_argument(
        "--input-schema-file",
        type=Path,
    )

    parser.add_argument(
        "--output-schema",
        type=str,
    )

    parser.add_argument(
        "--output-schema-file",
        type=Path,
    )

    parser.add_argument(
        "--meta-data",
        "--metadata",
        dest="meta_data",
        type=str,
    )

    parser.add_argument(
        "--meta-data-file",
        "--metadata-file",
        dest="meta_data_file",
        type=Path,
    )


def add_agent_argument(
    parser: argparse.ArgumentParser,
) -> None:
    parser.add_argument(
        "--agent_id",
        "--agent-id",
        dest="agent_id",
        type=uuid.UUID,
        required=True,
        help="Agent database ID.",
    )


def add_tool_id_argument(
    parser: argparse.ArgumentParser,
) -> None:
    parser.add_argument(
        "--tool_id",
        "--tool-id",
        dest="tool_id",
        type=uuid.UUID,
        nargs="+",
        required=True,
        help="One or more tool database IDs.",
    )


def add_binding_arguments(
    parser: argparse.ArgumentParser,
) -> None:
    binding_group = parser.add_mutually_exclusive_group(
        required=False
    )

    binding_group.add_argument(
        "--binding",
        type=str,
        help="Inline JSON object containing binding configurations.",
    )

    binding_group.add_argument(
        "--binding-file",
        type=Path,
        help="JSON file containing binding configurations.",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Register and bind custom tools."
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    # --------------------------------------------------------
    # Register tools
    # --------------------------------------------------------

    register_parser = subparsers.add_parser(
        "register-tools",
        help="Register custom tools without binding them.",
    )

    add_registration_arguments(register_parser)

    # --------------------------------------------------------
    # Bind existing tools
    # --------------------------------------------------------

    bind_parser = subparsers.add_parser(
        "bind-tools",
        help="Bind existing tools to an agent using database IDs.",
    )

    add_agent_argument(bind_parser)
    add_tool_id_argument(bind_parser)
    add_binding_arguments(bind_parser)

    # --------------------------------------------------------
    # Register and bind
    # --------------------------------------------------------

    register_bind_parser = subparsers.add_parser(
        "register-and-bind",
        help="Register tools and bind them to an agent.",
    )

    add_registration_arguments(register_bind_parser)
    add_agent_argument(register_bind_parser)
    add_binding_arguments(register_bind_parser)

    return parser


# ============================================================
# Command execution
# ============================================================

async def run(args: argparse.Namespace) -> None:
    registration_definitions = None
    binding_configs: dict[str, dict] = {}

    if args.command in (
        "register-tools",
        "register-and-bind",
    ):
        registration_definitions = load_registration_tools(args)

    if args.command == "bind-tools":
        binding_configs = load_binding_configs(
            binding_json=args.binding,
            binding_file=args.binding_file,
            key_type="uuid",
        )

    elif args.command == "register-and-bind":
        binding_configs = load_binding_configs(
            binding_json=args.binding,
            binding_file=args.binding_file,
            key_type="name",
        )

    # One transaction covers registration and binding.
    async with get_async_session() as db:
        async with db.begin():
            tool_repository = ToolRepository(db)
            agent_repository = AgentRepository(db)

            service = ToolService(tool_repository)

            if args.command == "register-tools":
                tools = await register_tools(
                    service=service,
                    definitions=registration_definitions,
                )

                print(
                    f"Registered/reused {len(tools)} tool(s)."
                )

                for tool in tools:
                    print(f"  {tool.name}: {tool.id}")

            elif args.command == "bind-tools":
                associations = await bind_tools_by_ids(
                    service=service,
                    tool_repository=tool_repository,
                    agent_repository=agent_repository,
                    agent_id=args.agent_id,
                    tool_ids=args.tool_id,
                    binding_configs=binding_configs,
                )

                print(
                    f"Bound {len(associations)} tool(s) "
                    f"to agent {args.agent_id}."
                )

            elif args.command == "register-and-bind":
                tools = await register_tools(
                    service=service,
                    definitions=registration_definitions,
                )

                associations = await bind_registered_tools(
                    service=service,
                    agent_repository=agent_repository,
                    agent_id=args.agent_id,
                    tools=tools,
                    binding_configs=binding_configs,
                )

                print(
                    f"Registered/reused {len(tools)} tool(s) "
                    f"and bound {len(associations)} tool(s) "
                    f"to agent {args.agent_id}."
                )

                for tool in tools:
                    print(f"  {tool.name}: {tool.id}")


# ============================================================
# Entry point
# ============================================================

def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    parser = build_parser()
    args = parser.parse_args()

    try:
        asyncio.run(run(args))

    except ValueError as exc:
        logger.error("%s", exc)
        sys.exit(1)

    except Exception:
        logger.exception("Custom tool operation failed.")
        sys.exit(1)


if __name__ == "__main__":
    main()

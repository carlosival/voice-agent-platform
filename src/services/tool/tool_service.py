from typing import Any
from uuid import UUID

from src.persistence.models import Tool, AgentToolAssociation
from src.persistence.repositories import ToolRepository
from workflows.utils.tools import ToolDefinition


class ToolService:

    def __init__(self, repository: ToolRepository):
        self.repository = repository


    async def register_custom_tools(
        self,
        custom_tools: list[dict],
    ) -> list[Tool]:

        registered = []

        for definition in custom_tools:
            tool = Tool(
                name=definition["name"],
                description=definition["description"],
                input_schema=definition["input_schema"],
                output_schema=definition.get("output_schema") or {},
                meta_data={
                    "provider": "composio",
                    "slug": slug,
                    "toolkit": toolkit_slug.lower() if toolkit_slug else None,

                    # JSON Schema defining the agent-specific binding config.
                    "config": {
                        "$schema": "https://json-schema.org/draft/2020-12/schema",
                        "title": "Configuration Tool Configuration",
                        "description": "Tool Configuration",
                        "type": "object",
                        "properties": {
                            "provider": {
                                "type": "string",
                                "description": "Tool Execution Provider",
                            },
                            "slug": {
                                "type": "string",
                                "description": "Tool Identification in the Execution Runtime",
                            },
                            "config": {
                                "type": "object",
                                "additionalProperties": True,
                            },
                        },
                        "required": ["provider", "slug"],
                        "additionalProperties": True,
                    },
                },
            )

            registered_tool = await self.repository.create_tool(tool)
            registered.append(registered_tool)

        return registered


    async def bind_custom_tools(
        self,
        agent_id: UUID,
        custom_tools: list[dict],
    ) -> list[AgentToolAssociation]:

        registered_tools = await self.register_custom_tools(
            custom_tools=custom_tools,
        )

        associations = []

        for tool in registered_tools:
            association = AgentToolAssociation(
                agent_id=agent_id,
                tool_id=tool.id,
            )

            association = await self.repository.bind_agent_tool(
                association
            )

            associations.append(association)

        return associations
    
    def _normalize_schema(self,schema: dict | None) -> dict:
        """Ensure the schema is a JSON Schema object."""
        schema = schema or {}

        if schema.get("type") == "object":
            return schema

        return {
            "type": "object",
            "properties": schema,
            "required": [],
            "additionalProperties": False,
        }

    async def create_tool(self, tool: Tool) -> Tool:
        """Create a catalog tool, or return the existing tool by name."""

        existing = await self.repository.get_tool_by_name(tool.name)

        if existing is not None:
            return existing

        return await self.repository.create_tool(tool)

    
    def _composio_to_model(self,
        composio_tool: Any,
        toolkit_slug: str | None = None,
    ) -> Tool:
        slug = composio_tool.slug

        return Tool(
            name=slug,
            description=composio_tool.description or "",
            input_schema=self._normalize_schema(
                composio_tool.input_parameters
            ),
            output_schema=composio_tool.output_parameters or {},
            meta_data= {
                "provider": "composio",
                "slug": slug,
                "toolkit": toolkit_slug.lower() if toolkit_slug else None,

                # JSON Schema defining the agent-specific binding config.
                "config": {
                    "$schema": "https://json-schema.org/draft/2020-12/schema",
                    "title": "Configuration Tool Configuration",
                    "description": "Tool Configuration",
                    "type": "object",
                    "properties": {
                        "provider": {
                            "type": "string",
                            "description": "Tool Execution Provider",
                        },
                        "slug": {
                            "type": "string",
                            "description": "Tool Identification in the Execution Runtime",
                        },
                        "config": {
                            "type": "object",
                            "additionalProperties": True,
                        },
                    },
                    "required": ["provider", "slug"],
                    "additionalProperties": True,
                },
        },
        )

    async def register_composio_tools(
        self,
        composio_tools: list[Any],
        toolkit_slug: str | None = None,
    ) -> list[Tool]:
        """Register Composio tools globally, without binding to an agent."""

        registered: list[Tool] = []
        processed_slugs: set[str] = set()

        for composio_tool in composio_tools:
            slug = composio_tool.slug

            if slug in processed_slugs:
                continue

            processed_slugs.add(slug)

            tool = self._composio_to_model(
                composio_tool=composio_tool,
                toolkit_slug=toolkit_slug,
            )

            registered_tool = await self.create_tool(tool)
            registered.append(registered_tool)

        return registered

    async def bind_agent_tool(
        self,
        agent_id: UUID,
        tool: Tool,
        config: dict | None = None,
        enable: bool = True
    ) -> AgentToolAssociation:
        """Bind an existing catalog tool to an agent."""

        existing = await self.repository.get_agent_tool_association(
            agent_id=agent_id,
            tool_id=tool.id,
        )

        if existing is not None:
            return existing

        association = AgentToolAssociation(
            agent_id=agent_id,
            tool_id=tool.id,
            config=config or {},
            enable=enable
        )

        return await self.repository.bind_agent_tool(association)

    async def bind_composio_tools(
        self,
        agent_id: UUID,
        composio_tools: list[Any],
        toolkit_slug: str | None = None,
    ) -> list[AgentToolAssociation]:
        """Register Composio tools and bind them to an agent."""

        registered_tools = await self.register_composio_tools(
            composio_tools=composio_tools,
            toolkit_slug=toolkit_slug,
        )

        associations: list[AgentToolAssociation] = []

        for tool in registered_tools:
            association = await self.bind_agent_tool(
                agent_id=agent_id,
                tool=tool,
            )
            associations.append(association)

        return associations
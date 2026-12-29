from typing import Any
from uuid import UUID

from src.persistence.models import Tool, AgentToolAssociation
from src.persistence.repositories import ToolRepository

class ToolService:

    def __init__(self, repository: ToolRepository):
        self.repository = repository


    async def register_custom_tools(
        self,
        custom_tools: list[dict],
    ) -> list[Tool]:

        registered = []

        for definition in custom_tools:
            name=definition.get("name")
            description=definition["description"]
            input_schema=definition["input_schema"]
            output_schema=definition.get("output_schema") or {}
            meta_data = definition.get("meta_data",{})
            toolkit = meta_data.get("toolkit", name)
            slug = meta_data.get("slug")
            config = meta_data.get("config", {})
            tool = Tool(
                name=name,
                description=description,
                input_schema=input_schema,
                output_schema=output_schema,
                meta_data={
                    "provider": "local",
                    "slug": slug,
                    "toolkit": toolkit,
                    # JSON Schema defining the agent-specific binding config.
                    "config": config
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
            enabled=enable
        )

        return await self.repository.bind_agent_tool(association)


    async def bind_tools(
    self,
    agent_id: UUID,
    tool_ids: list[UUID],
    enable: bool = True,
    ) -> list[AgentToolAssociation]:
        """Bind existing database tools to an agent by their UUIDs."""

        # Remove duplicate IDs while preserving order.
        tool_ids = list(dict.fromkeys(tool_ids))

        tools = await self.repository.get_tools_by_ids(tool_ids)

        tools_by_id = {tool.id: tool for tool in tools}

        missing_ids = [
            tool_id
            for tool_id in tool_ids
            if tool_id not in tools_by_id
        ]

        if missing_ids:
            missing = ", ".join(str(tool_id) for tool_id in missing_ids)
            raise ValueError(f"Tools not found in database: {missing}")

        associations: list[AgentToolAssociation] = []

        for tool_id in tool_ids:
            association = await self.bind_agent_tool(
                agent_id=agent_id,
                tool=tools_by_id[tool_id],
                enable=enable,
            )

            associations.append(association)

        return associations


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
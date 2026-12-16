from typing import Optional, Dict, Any, Union
import uuid

from src.persistence.repositories.tool_repository import (
    ToolRepository,
)
from src.persistence.models import (
    Agent,
    Tool,
    AgentToolAssociation,
)
from workflows.utils.tools import ToolDefinition


class ToolService:

    def __init__(self, repository: ToolRepository):
        self.repository = repository

    async def create_tool(self, definition: ToolDefinition) -> ToolDefinition:
            parameters = definition.parameters or {}

            if parameters.get("type") != "object":
                parameters = {
                    "type": "object",
                    "properties": parameters,
                    "required": [],
                    "additionalProperties": False,
                }

            name = definition.name  # capture plain values before any DB call
            
            tool = Tool(
                name=name,
                description=definition.description,
                input_schema=parameters,
                output_schema=definition.output_schema,
            )

            try:
                tool_result = await self.repository.create_tool(tool)
            except IntegrityError:
                # The repository already rolled back, so the session is usable again.
                existing = await self.repository.get_tool_by_name(name)
                if existing is None:
                    # Integrity error wasn't a duplicate name (some other constraint).
                    raise
                tool_result = existing
            except Exception:
                raise

            return ToolDefinition(
                id=tool_result.id,
                name=tool_result.name,
                description=tool_result.description,
                input_schema=tool_result.input_schema,
                output_schema=tool_result.output_schema or {},
            )

        

    async def bind_agent_tool(
        self,
        agent_id: str,
        definition: ToolDefinition,
    ) -> ToolDefinition:

        data = self._to_persistence_data(definition)

        persitent_tool_def = await self.create_tool(definition)

        agent_tool_assoc = AgentToolAssociation(agent_id=agent_id, tool_id=persitent_tool_def.id, config=persitent_tool_def.config)

        try:
            await self.repository.bind_agent_tool(
                agent_tool_assoc
            )
            return True
        except Exception:
                raise
        
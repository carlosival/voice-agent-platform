

from typing import Any, Iterable
from .tool_types import ToolDefinition

def to_openai_tool(tool: ToolDefinition) -> dict:
    """
    Converts an internal ToolDefinition into
    OpenAI-compatible function tool format.
    """

    parameters = tool.parameters

    # Convert the properties map into a JSON Schema object
    if "type" not in parameters:
        parameters = {
            "type": "object",
            "properties": parameters,
            "required": [],
            "additionalProperties": False,
        }

    return {
        "type": "function",
        "function": {
            "name": tool.name,
            "description": tool.description,
            "parameters": parameters,
        },
    }


def to_openai_tools(
    tools: Iterable[ToolDefinition] | None,
) -> list[dict]:
    if not tools:
        return []

    return [to_openai_tool(tool) for tool in tools]
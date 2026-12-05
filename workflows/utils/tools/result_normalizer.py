import json
from typing import Any


def normalize_tool_result(tool_result: Any) -> str:
    """
    Normalize a tool execution result into a non-empty string.

    Expected ToolResult:
        {
            "id": "tool_call_id",
            "result": {...}
        }

    Or:
        {
            "id": "tool_call_id",
            "error": "Something went wrong"
        }
    """

    def serialize(value: Any) -> str:
        if isinstance(value, str):
            return value.strip()

        if value is None:
            return "null"

        if isinstance(value, (dict, list, tuple)):
            return json.dumps(
                value,
                ensure_ascii=False,
                default=str,
            )

        if isinstance(value, (int, float, bool)):
            return str(value)

        return str(value)

    if tool_result is None:
        return "Tool executed without returning a result."

    if isinstance(tool_result, dict):

        # Execution error
        if tool_result.get("error") is not None:
            return f"Tool execution failed: {serialize(tool_result['error'])}"

        # Successful execution
        if "result" in tool_result:
            result = tool_result["result"]

            if result is None:
                return "Tool executed successfully without a result."

            normalized = serialize(result)

            return normalized or "Tool executed successfully."

        # Dictionary without result/error
        normalized = serialize(tool_result)
        return normalized or "Tool returned an empty response."

    normalized = serialize(tool_result)

    return normalized or "Tool returned an empty response."
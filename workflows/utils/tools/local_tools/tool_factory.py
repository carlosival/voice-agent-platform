from typing import Any

from .registry import TOOL_REGISTRY

class ToolFactory:

    @staticmethod
    def create(
        name: str,
        tool_exec_context: dict[str, Any],
    ):

        tool_class = TOOL_REGISTRY.get(name)
        allowed_tools = tool_exec_context.get("runtime",{}).get("allowed_tools",{})
        tool_definition = allowed_tools.get(name)

        if tool_definition.provider != "local":
            raise ValueError(f"Error Routing Tool: {name}, provider {tool_definition.provider} Routing a none local tool")


        if tool_class is None:
            raise ValueError(f"Unknown tool: {name}")

        # Agent-specific tool configuration
        tool_config = tool_definition.config
        

        # Session/runtime dependencies
        runtime = tool_exec_context.get("runtime", {})

        ''' 
            Should think a more specific runtime.
            {   
                ...
                session_id: '122_121'
                resource: {}
                ...
            }
        '''

        return tool_class(
            config=tool_config,
            runtime=runtime,
        )
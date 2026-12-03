from .endtool import EndConversationTool

TOOL_REGISTRY = {
    EndConversationTool.name: EndConversationTool,
}

__all__ = ["TOOL_REGISTRY"]
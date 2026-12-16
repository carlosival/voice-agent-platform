
from src.clients.composio import get_composio_client


def from_composio_tool(raw) -> ToolDefinition:
    """Map a raw Composio tool into the internal ToolDefinition."""
    toolkit_slug = getattr(getattr(raw, "toolkit", None), "slug", None)

    return ToolDefinition(
        id=raw.slug,
        name=raw.slug,  # e.g. GITHUB_CREATE_ISSUE; already OpenAI-safe
        description=raw.description or raw.name,
        parameters=raw.input_parameters or {"type": "object", "properties": {}},
        output_schema=raw.output_parameters or {},
        config={
            "provider": "composio",
            "slug": raw.slug,
            "toolkit": toolkit_slug,
        },
    )


def load_composio_toolkit(*toolkits: str, limit: int = 50) -> list[ToolDefinition]:
    """Load every tool in one or more toolkits (e.g. 'GITHUB', 'GMAIL')."""
    composio = get_composio_client()
    raw_tools = composio.tools.get_raw_composio_tools(toolkits=list(toolkits), limit=limit)
    return [from_composio_tool(t) for t in raw_tools]


def load_composio_tools(*slugs: str) -> list[ToolDefinition]:
    """Load specific tools by slug."""
    composio = get_composio_client()
    raw_tools = composio.tools.get_raw_composio_tools(tools=list(slugs))
    return [from_composio_tool(t) for t in raw_tools]
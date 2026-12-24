from dataclasses import dataclass, field
from typing import Optional, Any, Protocol, Dict

@dataclass
class ToolResult:
    """This is the result of Tool execution """
    id:        str
    result:    Optional[Any] = None
    error: Optional[str] = None

@dataclass
class ToolCallChunk:
    """This is a chunk of tool call Openai style """
    id:        str
    name:      str
    arguments: str  # raw JSON string, parsed by executor

@dataclass
class CodeChunk:
    """This is a chunk of code Openai style """
    id:        str
    code:      str


@dataclass
class ToolDefinition:
    id: str
    name: str
    description: str
    parameters: Dict[str, Any]
    output_schema: Dict[str, Any]
    meta_data: Dict[str, Any]
    config: Dict[str, Any] = field(default_factory=dict)

    @property
    def provider(self) -> str:
        return self.config.get("provider", "local")

    @property
    def slug(self) -> str:
        return self.config.get("slug", None)

    @property
    def schedule(self) -> Dict[str, Any]:
        return self.config.get("schedule") or {}
        

    @property
    def resumable(self) -> Dict[str, Any]: 
        return self.config.get("resumable") or {}
        

    @property
    def awaitable(self) -> Dict[str, Any]: 
        return self.config.get("awaitable") or {}
        

class BaseToolExecutor(Protocol):
    
   
    async def execute(
        self,
        tc: ToolCallChunk, 
        tool_exec_ctx: Dict[str, Any],
    ) -> ToolResult:
        ...



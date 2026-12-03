import json, time, asyncio
from typing import TypedDict, Dict, Optional, Any
from ..tool_types import ToolCallChunk, ToolResult, BaseToolExecutor
from opentelemetry.trace import Status, StatusCode, set_span_in_context

from openinference.semconv.trace import (
    SpanAttributes,
    AudioAttributes,
    OpenInferenceSpanKindValues,
    OpenInferenceMimeTypeValues,
)

from ..executors import (

    LocalExecutor,   
    ComposioExecutor 
)

def get_executor(provider:str)-> Optional[BaseToolExecutor]:

    executors = {
        "local": LocalExecutor,
        "composio ": ComposioExecutor,
    }

    return executors[provider]


# Registry: name → async callable
#TOOL_REGISTRY: dict[str, ToolDefinition] = {}

import logging
logger = logging.getLogger(__name__)


async def execute_tool(
            tc: ToolCallChunk, 
            tool_exec_context: Dict[str, Any] = {}, 
            ) -> ToolResult:

    parent_span = tool_exec_context.get("runtime",{}).get("tracing_data",{}).get("parent_span", None)
    tracer = tool_exec_context.get("runtime",{}).get("tracing_data",{}).get("tracer", None)

    """Returns the tool result as a JSON string."""
    allowed_tools = tool_exec_context.get("runtime",{}).get("allowed_tools",{})
    tool_definition = allowed_tools.get(tc.name)
    
    logger.info(f"Tool {tc.name} found in allowed tool")
    if not tool:
        return {"id":tc.id, "error": f"Unknown or not allowed tool: {tc.name}"}

    # Each tool execution is a separate span under the turn.
    parent_ctx = (
        set_span_in_context(parent_span)
        if parent_span is not None
        else None
    )

    with tracer.start_as_current_span("tool.execution", context=parent_ctx) as span: 
        span.set_attribute(SpanAttributes.OPENINFERENCE_SPAN_KIND, OpenInferenceSpanKindValues.TOOL.value)
        span.set_attribute(SpanAttributes.TOOL_NAME, tc.name)
        span.set_attribute(SpanAttributes.TOOL_ID, tc.id or "")
        
        try:
            args = json.loads(tc.arguments) if tc.arguments.strip() else {}
            logger.info(f"Executing tool {tc.name} with arguments {args}")
            
            # smolagents Tool.forward() is synchronous – run in executor so the
            # async contract of execute_tool is preserved without blocking the loop.
            span.set_attribute(SpanAttributes.TOOL_PARAMETERS, args)
            
            loop = asyncio.get_event_loop()
            started_at = time.perf_counter()

            # Load Tool Executor by Provider
            tool_executor = get_executor(tool_definition.provider)

            result = await loop.run_in_executor(None, lambda: tool_executor.execute(tc, tool_exec_context))
            
            span.set_attribute(
                SpanAttributes.OUTPUT_VALUE,
                str(result) if result is not None else "",
            )
            
            span.set_status(Status(StatusCode.OK))
            
            logger.info(f"Tool {tc.name} returned result: {result}")
            return {"id": tc.id, "result": result}
        except asyncio.CancelledError as exc:
            span.set_attribute("tool.cancelled", True)
            span.set_status(Status(StatusCode.OK))
            return {"id": tc.id, "error": str(exc)}
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(
                Status(StatusCode.ERROR, str(exc))
            )
            return {"id": tc.id, "error": str(exc)}
        finally:
            span.set_attribute(
                "tool.execution.duration_ms",
                (time.perf_counter() - started_at) * 1000,
            )
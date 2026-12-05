import asyncio
from typing import Optional, Dict, Any
from httpx import AsyncClient
from workflows.utils.memory import IMemory
from workflows.utils.tools import ToolDefinition
from workflows.utils.tools.tool_types import ToolCallChunk, ToolResult
from workflows.utils.tools import execute_tool, to_openai_tools, normalize_tool_result
from workflows.utils.context.message_context_builder import build_chat_messages
from ..utils import call_llm_stream_openai
from workflows.steps.llm.types import LLMEvent
from workflows.signals import EndOfStream
import logging, re

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SENTENCE_ENDS = {",", ".",  "\n", "\r", "\n\n", "\r\n", "!", "?", "…", "。"}
BAD_PATTERNS = [
            r"\*\*.*?\*\*",          # Markdown bold
            r"\#+ .*",               # Markdown headers
            r"<[^>]*>",              # XML/HTML tags (like <function=...></function>)
            r"\[.*?\]",              # Bracketed text annotations
            r"`{1,3}.*?`{1,3}",      # Code snippets
        ]

DOT_TERMINATORS = {".", "…", "。"}

TRAILING_EMAIL_OR_DOMAIN_RE = re.compile(
    r"(?:"
    r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"   # e.g. user.name@domain.com
    r"|https?://\S+"                                       # e.g. https://example.com
    r"|\b[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?:/\S*)?"       # e.g. sub.domain.es or example.com
    r"|\b\d+\.\d+"                                         # e.g. 3.14 or 10.5
    r")\.?$",
    re.IGNORECASE,
)

def sanitize_sentence(text: str) -> str:
        """
        Cleans up a complete sentence before handing it to the TTS engine.
        """
        if not text:
            return ""
        
        # 1. Remove systemic noise, tags, and markdown formatting
        cleaned = text
        for pattern in BAD_PATTERNS:
            cleaned = re.sub(pattern, "", cleaned)
            
        # 2. Normalize text numbers or symbols that sound weird when spoken
        cleaned = cleaned.replace("%", " por ciento")
        cleaned = cleaned.replace("&", " y ")
        
        # 3. Clean up accidental double spaces left behind by removals
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        
        return cleaned

def is_sentence_boundary(buffer: str, min_chars: int = 25) -> bool:
    stripped = buffer.strip()
    if not stripped or len(stripped) < min_chars:
        return False

    # Newlines, question/exclamation marks, etc. are safe boundaries once min_chars is met
    if stripped[-1] in SENTENCE_ENDS:
        return True

    # For a trailing dot, avoid flushing if it belongs to an email, domain, URL, or decimal
    if stripped[-1] in DOT_TERMINATORS:
        if not buffer.endswith((" ", "\t", "\n", "\r")):
            return False

        if TRAILING_EMAIL_OR_DOMAIN_RE.search(stripped):
            return False

        return True

    return False


'''
 THIS IS A WORKER FOR STREAMING LLM RESPONSES with a TOOL CALLING LOOP
    ADD MORE LOGIC LIKE:
    - EVALS
    - TOKEN/COST LIMITS
    - RETRY LOGIC
    - ETC
'''

async def post_tool_call(
    mapped_calls: list[ToolCallChunk],
    results: list[ToolResult],
    tool_exec_context: Dict[str, Any]
) -> list[(ToolCallChunk, ToolResult)] | EndOfStream | None:

    logger.info(f"list of ToolChunks: {mapped_calls}")
    logger.info(f"list of Results: {results}")
    memory = tool_exec_context.get("runtime",{}).get("memory")
    tracing_data = tool_exec_context.get("runtime",{}).get("tracing_data")
    
    # Add tools calls and results to message history
    await memory.add_tools_calls(mapped_calls)
    
    # Normalize every result here
    normalized_results = []

    for result in results:
        tool_call_id = result["id"]

        if "error" in result:
            content = f"Tool execution failed: {result['error']}"
        else:
            content = normalize_tool_result(result.get("result"))

        normalized_results.append({
            "id": tool_call_id,
            "result": content,
        })
    
    await memory.add_tools_results(normalized_results)
    
    if EndOfStream in [type(r.get("result", None)) for r in results]:
        logger.info("[llm_stream] EndOfStream from tool result. Finishing conversation.")
        return EndOfStream()
                  
    zip_tc_results = zip(mapped_calls, results, strict=True)
    return list(zip_tc_results)

                        
                        


async def call_llm_stream_openai_worker(
    text: str,
    memory: IMemory, # The last message is the user input already included in memory
    tools: dict[str, ToolDefinition] = None,
    http_client: Optional[AsyncClient] = None,
    tracing_data: Optional[dict] = None, # {"tracer": tracer, "parent_span": turn_span}
    model: Optional[str] = None,
    system_prompt: Optional[str] = None,
    provider_url: str = None,
    api_key: str = None,
    llm_config: Optional[dict] = {},
    queue: asyncio.Queue = None
    ):
        
        sentence_queue = queue
        buffer = ""


        # ─────────────────────────────────────────────
        # Moment of apply all SYNC PRE-PROCESSING HOOKS before build the prompt
        # ─────────────────────────────────────────────

        ''' 
            # TODO: Implement this
            # hooks is a list of sync functions that will be applied to the user text before building the prompt
            # hooks = llm_config.get("hooks", [])
            pro_text = text
            for hook in hooks:
                pro_text = hook(pro_text)
        '''

        # ─────────────────────────────────────────────
        # END OF SYNC PRE-PROCESSING HOOKS
        # ─────────────────────────────────────────────

        # ─────────────────────────────────────────────
        # Build the prompt, messages and tools schema 
        # this dependes of prompt strategy this case if for conversational only.
        # ─────────────────────────────────────────────

        # Build messages from history
        messages = await build_chat_messages(memory, system_prompt, text)
        
        # Build tools schema safely (Tool Schema depends on the LLM provider) 

        logger.info("Tools registry type: %s", type(tools).__name__)

        for key, tool in tools.items():
            logger.info(
                "Tool key=%s | type=%s | name=%r | description=%r | parameters_type=%s",
                key,
                type(tool).__name__,
                getattr(tool, "name", None),
                getattr(tool, "description", None),
                type(getattr(tool, "parameters", None)).__name__,
            )

        
        if tools:
            tools_schema = to_openai_tools(tools.values())
            logger.info(f"DEBUG: tools_schema value is {tools_schema}")
        else:
            tools_schema = None

        logger.info("Converted tools schema: %r", tools_schema)

        for index, tool in enumerate(tools_schema):
            if not isinstance(tool, dict):
                raise TypeError(
                    f"Invalid tool schema at index {index}: "
                    f"expected dict, got {type(tool).__name__}: {tool!r}"
                )
        
        tool_calls_acc: dict[int, dict] = {}
        full_response = ""

        logger.info("[LLM Worker] ENTERED worker")

        try:
            logger.info("[LLM Worker] Calling provider")

            async for event in call_llm_stream_openai(
                messages=messages, 
                tools=tools_schema,
                http_client=http_client, 
                tracing_data=tracing_data,
                model=model,
                provider_url=provider_url,
                api_key=api_key,
                llm_config=llm_config
                ):
                
                event_type = event["event"]
                data = event["data"]
                
                logger.info(
                "[LLM Worker] Provider event: %s",
                event.get("event")
            )


                # ─────────────────────────────────────────────
                # TOKEN STREAM
                # ─────────────────────────────────────────────
                if event_type == "token":

                    # Post Processing Hooks per valuable chunks of data.
                    # You can work with allucination mesuare here, per valuable chunks of data.
                    buffer   += data
                    
                    if is_sentence_boundary(buffer, min_chars=25):
                            logger.info(f"[llm_stream] Flushing sentence: '{buffer.strip()}'")
                            raw_sentence = buffer.strip()
                
                            # Apply the broad voice sanitization
                            clean_sentence = sanitize_sentence(raw_sentence)
                            
                            # Crucial Voice Safety Check: 
                            # If the LLM only outputted an XML tag (like <function=end_conversation></function>),
                            # the clean_sentence will now be empty "". We must NOT queue empty text to TTS.
                            if clean_sentence:
                                logger.info(f"[llm_stream] Flushing sentence: '{clean_sentence}' (Raw: '{raw_sentence}')")
                                sentence_queue.put_nowait(clean_sentence)
                            else:
                                logger.warning(f"[llm_stream] Dropped hallucinated syntax chunk: '{raw_sentence}'")
                            
                            # Always reset the buffer regardless
                            full_response += buffer
                            buffer = ""
                # ─────────────────────────────────────────────
                # TOOL CALL REDUCTION ONLY
                # ALL SYNC POSTPROCESSING HOOKS MUST BE DONE AFTER CORRESPONDING FINISH EVENT
                # ─────────────────────────────────────────────
                elif event_type == "tool_call":

                    tc = data

                    idx = tc["index"]

                    if idx not in tool_calls_acc:
                        tool_calls_acc[idx] = {
                            "id": "",
                            "name": "",
                            "arguments": "",
                        }

                    if tc.get("id"):
                        tool_calls_acc[idx]["id"] = tc["id"]

                    if fn := tc.get("function", {}):

                        tool_calls_acc[idx]["name"] += fn.get("name", "")
                        arg_chunk = fn.get("arguments", "")
                        if arg_chunk and arg_chunk != "null":   # ← skip "null" sentinel
                            tool_calls_acc[idx]["arguments"] += arg_chunk   
                # ─────────────────────────────────────────────
                # FINISH HANDLING EXECUTE POSTPROCESSING SYNC HOOKS AFTER ALL TOKENS ARE RECEIVED
                # ─────────────────────────────────────────────
                elif event_type == "finish":

                    reason = data

                    logger.info(
                        f"[llm_stream] finish reason: {reason}"
                    )

                    # ─────────────────────────────────────────────
                    # Normal Finish — model completed naturally, no tools requested
                    # ─────────────────────────────────────────────
                    if reason == "stop":
                        # Nothing left to accumulate — any trailing partial sentence in
                        # `buffer` still gets flushed after the loop ends (existing code).
                        # This is the spot for post-processing hooks that should run
                        # once per full assistant turn (not per tool-call round):
                        #   - append the assistant's full text response to memory/history
                        #   - run evals / logging / cost tracking / rules / bussiness logic check, etc
                        #   - signal "end of assistant turn" downstream if your consumer needs it
                        logger.info("[llm_stream] Normal finish — assistant turn complete.")
                        if buffer.strip():
                            logger.info(f"[llm_stream] Flushing remainder: '{buffer.strip()}'")
                            buff_stripe = buffer.strip()
                            full_response += buff_stripe
                            sentence_queue.put_nowait(buff_stripe)

                    elif reason == "length":
                        logger.warning("[llm_stream] Response truncated due to max token limit.")
                        # Consider still flushing buffer / notifying downstream that output was cut off

                    elif reason == "content_filter":
                        logger.warning("[llm_stream] Response stopped by content filter.")

                    # ─────────────────────────────────────────────
                    # TOOL CALL EXECUTION AND OTHER POSTPROCESSING HOOKS
                    # ─────────────────────────────────────────────
                    if reason == "tool_calls":

                        mapped_calls = [
                            ToolCallChunk(
                                id=acc["id"],
                                name=acc["name"],
                                arguments=acc["arguments"],
                            )
                            for acc in tool_calls_acc.values()
                        ]

                        logger.info(
                            f"[llm_stream] Reduced tool calls: {mapped_calls}"
                        )

                        try:
                            results = await asyncio.gather(
                                *(
                                    execute_tool(
                                        tc,
                                        tool_exec_context={
                                            "runtime":{
                                              "tracing_data": tracing_data,
                                              "allowed_tools": tools 
                                              }}
                                        
                                    )
                                    for tc in mapped_calls
                                )
                            )

                            # tools post execution should validates result, bussiness logic, Semantic Layer, Ontological Layer, normalize and update history, 
                            # return signals
                            signal = await post_tool_call(mapped_calls, results, tool_exec_context={'runtime':{'memory':memory, 'tracing_data':tracing_data}})

                            # Exactly one component owns signal delivery.
                            if signal is not None:
                                sentence_queue.put_nowait(signal)

                        finally:
                            tool_calls_acc.clear()

                    await sentence_queue.put(None)

        except asyncio.CancelledError as cancel_error:
            logger.info("[llm_stream] Cancelled by signal.")
            
            parent_span = (tracing_data or {}).get("parent_span")
            partial_output = (full_response + buffer).strip()

            if parent_span is not None and parent_span.is_recording():
                parent_span.add_event(
                    name="llm_worker.barge_in_cancelled",
                    attributes={
                        "barge_in.occurred": True,
                        "llm.model": model or "",
                        "llm.partial_response_chars": len(partial_output),
                        "llm.partial_response": partial_output[:1000],  # guard payload size
                        "llm.pending_tool_calls": len(tool_calls_acc),
                    },
                )
                parent_span.set_attribute("barge_in.occurred", True)
            sentence_queue.put_nowait(cancel_error)
        except Exception as e:
            logger.error(f"[llm_stream] Unexpected error in worker: {e}", exc_info=1)
            sentence_queue.put_nowait(e)
        

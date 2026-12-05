'''
 Responsible of process with workers Frame, Signals, Data.  
'''

from typing import Dict, AsyncGenerator
from .workers import call_llm_stream_openai_worker, get_llm_provider_worker, get_provider_url, extract_state_updates
from workflows.signals import SignalFrame, WarmUp, AskUserStillThere, EndOfStream, StartSpeaking, EndOfSentences
from workflows.utils.tools import ToolDefinition
from workflows.utils.context.prompts.prompt_render import render_prompt
from opentelemetry.trace import Span, Status, StatusCode, set_span_in_context
from yaafpy.types import ExecContext
import logging, asyncio, os


from openinference.semconv.trace import (
    SpanAttributes,
    AudioAttributes,
    OpenInferenceSpanKindValues,
    OpenInferenceMimeTypeValues,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

EXTRACTOR_MODEL="openai/gpt-oss-20b"
EXTRACTOR_LLM_KEY = os.getenv("EXTRACTOR_LLM_KEY", None)
EXTRACTOR_LLM_PROVIDER = "groq"

if not EXTRACTOR_LLM_KEY:
    raise Exception(f"EXTRACTOR_LLM_KEY not set")


def on_llm_task_done(task: asyncio.Task):
    if task.cancelled():
        logger.warning("[LLM Task] Cancelled")
        return

    exc = task.exception()

    if exc:
        logger.error(
            "[LLM Task] Failed: %s",
            exc,
            exc_info=exc
        )
    else:
        logger.info("[LLM Task] Completed successfully")

async def llm_stream(
    source: AsyncGenerator,
    ctx:    ExecContext,
) -> AsyncGenerator[str, None]:
    """
    Decides based on the context what inference provider to use and calls the provider.
    """

    current_task = None
    sentence_queue = None  # ← initialize to None, not unbound
    http_client:     httpx.AsyncClient = ctx.shared_data["resources"]["http_client"]
    message_history: InMemoryMemory = ctx.shared_data["message_history"]
    tools: dict[str, ToolDefinition] = ctx.shared_data.get("tools", {}) 
    system_prompt = ctx.shared_data.get("system_prompt", "")
    prompt_template = ctx.shared_data.get("prompt",{}).get("template", "")
    prompt_input = ctx.shared_data.get("prompt",{}).get("input", "")
    provider_name = ctx.shared_data["llm_config"]["engine"]
    provider_url = get_provider_url(provider_name)
    model = ctx.shared_data["llm_config"]["model"]
    llm_config = ctx.shared_data["llm_config"]
    api_key = ctx.shared_data["llm_api_key"]
    tracer = ctx.shared_data["resources"]["tracer"]

    state_config = ctx.shared_data.get("state", None)
    state_schema =  state_config.get("schema", None) if state_config else None
    state = state_config.get("value", None) if state_config else None
    state_task = None

    turn_trace = None
    
    timeout_limit = 5.0
    
    
    try:
        async for item in source:

            if isinstance(item, Span):
                turn_trace = item
                yield item
                continue

            if isinstance(item, WarmUp):
                logger.info("LLM: WarmUp received. Generating initial greeting...")
                # Option A: A hardcoded greeting (fastest)
                yield item

            if isinstance(item, EndOfStream):
                yield item
                break
            if isinstance(item, AskUserStillThere) and current_task and current_task.done():
                yield item
            
            if isinstance(item, StartSpeaking):
                logger.info(" [INTERRUPT] llm_stream received StartSpeaking. Cancelling current LLM task.")
                was_generating = current_task is not None and not current_task.done()
                logger.info(
                    "[INTERRUPT] llm_stream received StartSpeaking. was_generating=%s",
                    was_generating,
                )

                if turn_trace is not None and turn_trace.is_recording():
                    turn_trace.add_event(
                        name="user.start_speaking",
                        attributes={
                            "barge_in.interrupted_llm": was_generating,
                        },
                    )
                    if was_generating:
                        turn_trace.set_attribute("barge_in.occurred", True)

                if current_task:
                    current_task.cancel()
                    await asyncio.gather(current_task, return_exceptions=True)
                    current_task = None
                    sentence_queue = None  # ← orphan it, GC handles cleanup, no drain needed
                yield item


            if isinstance(item, str):
                logger.info(f"[llm_stream] Received string Question: {repr(item)}")
                timeout_curr = 2.0
                sentence_queue = asyncio.Queue()  # ← fresh queue per request, not shared state
                full_response = ""
                tool_calls = []
                
                
                parent_ctx = set_span_in_context(turn_trace)

                if state and state_schema:
                    '''
                        This portion of code is intenting to extract information
                        from the conversation. We call this (conversation state)
                    '''
                    

                    # 1. Start background state extraction
                    if state_task and not state_task.done():
                        # The previous turn should normally have been reconciled
                        await state_task

                    
                    span_llm_extraction =   tracer.start_span("llm.tool_loop", context=parent_ctx) 
                    state_task = asyncio.create_task(
                        extract_state_updates(
                            user_text=item,
                            current_state=state, # Dark pattern state is update in place inside the worker.
                            memory=message_history,
                            state_schema=state_schema,
                            http_client=http_client,
                            provider_url=get_provider_url(EXTRACTOR_LLM_PROVIDER),
                            api_key=EXTRACTOR_LLM_KEY,
                            tracing_data={"tracer": tracer, "parent_span": span_llm_extraction},
                            model=EXTRACTOR_MODEL,
                            
                        )
                    )
                
                
                
                span_llm_loop = tracer.start_span("llm.tool_loop", context=parent_ctx)
                span_llm_loop.set_attribute(SpanAttributes.INPUT_VALUE, item)
                # The extra function to call for a llm provider bring flexibility at runtime
                
                # It allows to add new providers it one is down 
                if state: 
                    # is a dinamic prompt recalculate the template with the current_state
                    system_prompt = render_prompt(prompt_template, state, prompt_input)
                
                logger.info("[LLM Stream] Creating LLM worker task")

                current_task = asyncio.create_task(get_llm_provider_worker(provider_name, model)(
                                            text=item,
                                            memory=message_history, 
                                            tools=tools, 
                                            http_client=http_client,
                                            tracing_data={"tracer": tracer, "parent_span": span_llm_loop},
                                            model=model,
                                            system_prompt=system_prompt,
                                            provider_url=provider_url,
                                            api_key=api_key,
                                            llm_config=llm_config,
                                            queue=sentence_queue,
                                            ))

                current_task.add_done_callback(on_llm_task_done)
                # Consume from queue until None or Interrupted

                IDLE_TIMEOUT = 15.0
                MAX_IDLE_TIMEOUTS = 2

                idle_timeouts = 0

                while True:
                    try:

                        logger.info(
                            "[LLM Consumer] Waiting for queue event. qsize=%d",
                            sentence_queue.qsize()
                        )

                        # 1. WAIT WITH TIMEOUT
                        # If LLM doesn't yield a sentence in 5s, send a placeholder
                        item_from_queue = await asyncio.wait_for(
                            sentence_queue.get(), 
                            timeout=IDLE_TIMEOUT
                        )

                        logger.info(
                            "[LLM Consumer] Received event: type=%s qsize=%d",
                            type(item).__name__,
                            sentence_queue.qsize()
                        )

                        # A reset on every received event
                        idle_timeouts = 0

                        if isinstance(item_from_queue, list): # List of ToolCallChunk and results
                            
                            for tool_chunk, result in item_from_queue:
                                logger.info(f"[llm_stream] Tool call result: {tool_chunk.name} -> {result}")

                            # Call LLM again with tool results included
                            if current_task and not current_task.done():
                                current_task.cancel()
                                await asyncio.gather(current_task, return_exceptions=True)
                                
                                # I think is not need to clean the queue here, should be clean
                                logger.info(f"[llm_stream_sentence_queue] is empty: {sentence_queue.empty()}")
                            
                            # The extra function to call for a llm provider bring flexibility at runtime
                            # It allows to add new providers it one is down or not available  

                            if state: 
                                # is a dinamic prompt recalculate the template with the current_state
                                system_prompt = render_prompt(prompt_template, state, prompt_input)

                            current_task = asyncio.create_task(get_llm_provider_worker(provider_name, model)(
                                            text=item,
                                            memory=message_history, 
                                            tools=tools, 
                                            http_client=http_client,
                                            tracing_data={"tracer": tracer, "parent_span": span_llm_loop},
                                            model=model,
                                            system_prompt=system_prompt,
                                            provider_url=provider_url,
                                            api_key=api_key,
                                            llm_config=llm_config,
                                            queue=sentence_queue,
                                            ))
                            current_task.add_done_callback(on_llm_task_done)
                            
                            continue
                    

                        # 2. HANDLE RESULTS
                        if item_from_queue is None: # Normal finish
                            await message_history.add_user_message(item)
                            await message_history.add_ai_message(full_response, None) 
                            span_llm_loop.set_attribute(SpanAttributes.OUTPUT_VALUE, full_response)
                            # Add output value to the span with status ok
                            yield EndOfSentences()
                            break
                        
                        if isinstance(item_from_queue, EndOfStream):
                            logger.info("[llm_stream] EndOfStream from LLM worker. Finishing conversation.")
                            # Good bye message
                            await message_history.add_user_message(item)
                            await message_history.add_ai_message("Hasta luego", None)
                            await asyncio.sleep(0.8) # Wait for the TTS to finish and send EndOfStream
                            span_llm_loop.set_attribute(SpanAttributes.OUTPUT_VALUE, full_response)
                            yield EndOfStream()
                            break
                            

                        if isinstance(item_from_queue, Exception):
                            logger.info(f"LLM: Exception in worker: {item_from_queue}")
                            yield "Lo siento, tuve un problema técnico al procesar su pregunta."
                            break

                        # Refactor Tengo mis dudas sobre este branch si es correcto, Investigar
                        if isinstance(item_from_queue, asyncio.CancelledError):
                            logger.info("LLM: Loop cancelled during barge-in.")
                            # Remove Last user question without reply to prevent history pollution
                            if message_history.in_memory and message_history.in_memory[-1]['role'] == 'user':
                                await message_history.rewind_last_message_x(1)
                            break

                        
                        full_response += item_from_queue
                        yield item_from_queue # It's a real sentence

                    except asyncio.TimeoutError:
                        
                            idle_timeouts += 1

                            if idle_timeouts <= MAX_IDLE_TIMEOUTS:
                                logger.warning(
                                    "LLM is still processing. idle_timeouts=%s",
                                    idle_timeouts
                                )
                                yield "Sigo trabajando en ello."
                                continue

                            logger.error("LLM idle timeout exceeded")

                            if current_task and not current_task.done():
                                current_task.cancel()
                                await asyncio.gather(
                                    current_task,
                                    return_exceptions=True
                                )

                            yield "Lo siento, tuve un problema técnico."
                            break

                    except asyncio.CancelledError:
                        logger.info("LLM: Loop cancelled during barge-in.")
                        raise
                    
                    except Exception as e:
                        logger.error(f"LLM: Unexpected error in consumer: {e}")
                        yield "Hubo un error inesperado."
                        break
                
    except asyncio.CancelledError:
        logger.info("LLM: Producer cancelled.")
        raise  # let it propagate cleanly
    except Exception as e:
        logger.error(f"LLM: Unexpected error in producer: {type(e).__name__}: {e!r}", exc_info=1)
        # or even better, get the traceback:
        logger.exception("LLM: Unexpected error in producer")
        yield "Hubo un error inesperado."
    finally:
        if span_llm_loop:
            span_llm_loop.end()
        if span_llm_extraction:    
            span_llm_extraction.end()
        # Cleanup task if it was orphaned by an error or cancellation
        if current_task and not current_task.done():
            current_task.cancel()
            await asyncio.gather(current_task, return_exceptions=True)

        if state_task and not state_task.done():
            state_task.cancel()
            await asyncio.gather(state_task, return_exceptions=True)

        #if sentence_queue:
        #    sentence_queue.put_nowait(None) # EOF
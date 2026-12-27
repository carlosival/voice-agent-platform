
from typing import Any, Union

# RefactorRemove smolaagent Tool Execution Definition and provide my own dependency.
from smolagents import Tool

from workflows.signals import EndOfStream
import logging
logger = logging.getLogger(__name__)


class EndConversationTool(Tool):
    name = "end_conversation"
    description = "Use this tool when you consider the conversation is finished."
    inputs = {
        "reason": {
            "type": "string",
            "description": "Reason for ending the conversation.",
            "nullable": True,
        }
    }
    output_type = "any"
    
    def __init__(
        self,
        config: dict | None = None,
        runtime: dict | None = None,
        **kwargs,
    ):
        super().__init__(**kwargs)

        self._cfg = config or {}
        self._runtime = runtime or {}

    def forward(self, reason: str | None = None) -> Any:
        # None (omitted by the LLM) means "yes"; otherwise only explicit yes-values end the call
        logger.info(
            "[EndConversationTool] Ending conversation. Reason: %s",
            reason or "Not specified",
        )
        return EndOfStream()

        
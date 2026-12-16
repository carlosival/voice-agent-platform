from typing import Any

from src.clients.composio import get_composio_client
from .composio_tool import ComposioSessionTool

import asyncio


class ComposioToolFactory:



    @staticmethod
    async def get_session(
        runtime: dict,
    ):

        # Existing Composio SDK client
        composio = get_composio_client()

        composio_config = runtime.setdefault("composio", {})

        session = composio_config.get("session")

        if session is not None:
            return session

        # Create a per-runtime lock.
        # No await occurs between checking and assigning it.
        lock = runtime.get("_composio_session_lock")

        if lock is None:
            lock = asyncio.Lock()
            runtime["_composio_session_lock"] = lock

        async with lock:

            session_id = composio_config.get("session_id")

            if session_id:
                session = composio.sessions.use(session_id)

            else:
                user_id = runtime.get("user_id")

                if not user_id:
                    raise ValueError("Missing user_id")

                session = composio.sessions.create(
                    user_id=user_id
                )

                composio_config["session_id"] = session.session_id

            composio_config["session"] = session

            return session


    @staticmethod
    async def create(
        name: str,
        tool_exec_context: dict[str, Any],
    ):

        runtime = tool_exec_context.get("runtime", {})

        allowed_tools = runtime.get("allowed_tools", {})
        tool_definition = allowed_tools.get(name)

        if not tool_definition:
            raise ValueError(f"Unknown Composio tool: {name}")

        if tool_definition.provider != "composio":
            raise ValueError(
                f"Tool {name} is not a Composio tool"
            )

        session = await ComposioToolFactory.get_session(runtime)

        # Composio tool slug
        slug = tool_definition.slug

        if not slug:
            raise ValueError(
                f"Missing Composio slug for tool {name}"
            )

        return ComposioSessionTool(
            session=session,
            slug=slug,
        )
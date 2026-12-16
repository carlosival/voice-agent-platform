from src.clients.composio import get_composio_client

import logging

from typing import Optional, Any

from composio import AsyncComposio

logger = logging.getLogger(__name__)


class ComposioAuthError(Exception):
    """Composio authentication operation failed."""


class ComposioService:
    def __init__(self, client: Optional[AsyncComposio] = None):
        self.client = client or get_composio_client()

    async def authorize(
        self,
        user_id: str,
        toolkit: str,
        callback_url: Optional[str] = None,
        alias: Optional[str] = None,
    ) -> dict[str, Any]:
        """Generate a Connect Link for a user. Does not wait for OAuth completion."""
        if not user_id or not toolkit:
            raise ValueError("user_id and toolkit are required")

        # Only pass optional args that were provided, so an SDK version
        # without `alias` doesn't break callers who don't use it.
        kwargs: dict[str, Any] = {}
        if callback_url:
            kwargs["callback_url"] = callback_url
        if alias:
            kwargs["alias"] = alias

        try:
            session = await self.client.create(
                user_id=user_id,
                manage_connections=False,
            )
            connection_request = await session.authorize(toolkit, **kwargs)
        except Exception as exc:
            logger.exception(
                "Composio authorization failed: user=%s toolkit=%s", user_id, toolkit
            )
            raise ComposioAuthError(f"Unable to authorize toolkit: {toolkit}") from exc

        logger.info(
            "Composio authorization initiated: user=%s toolkit=%s", user_id, toolkit
        )
        return {
            "user_id": user_id,
            "toolkit": toolkit,
            "redirect_url": connection_request.redirect_url,
            "connection_id": getattr(connection_request, "id", None),  # verify attr name
        }

    async def wait_for_connection(
        self,
        connection_id: str,
        timeout: float = 60,
    ) -> Any:
        """
        Wait for OAuth completion by connected-account ID.
        For CLI/background workflows, not the normal HTTP authorize endpoint.
        """
        try:
            return await self.client.connected_accounts.wait_for_connection(
                connection_id,
                timeout=timeout,
            )
        except Exception as exc:
            logger.error("Composio connection verification failed: id=%s", connection_id)
            raise ComposioAuthError("Unable to complete Composio connection") from exc
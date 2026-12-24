
import os
import asyncio
import inspect
import logging
from typing import Optional

from composio import AsyncComposio

logger = logging.getLogger(__name__)

_client: Optional[AsyncComposio] = None
_client_lock = asyncio.Lock()


def _create_composio_client() -> AsyncComposio:
    """Create an AsyncComposio client."""
    api_key = os.getenv("COMPOSIO_API_KEY")

    if not api_key:
        raise RuntimeError("COMPOSIO_API_KEY must be set.")

    client = AsyncComposio(api_key=api_key)

    logger.info("AsyncComposio client initialized successfully.")

    return client


async def get_composio_client() -> AsyncComposio:
    """Return the shared AsyncComposio client, creating it if necessary."""
    global _client

    async with _client_lock:
        if _client is None:
            _client = _create_composio_client()

        return _client


async def check_composio_connection() -> bool:
    """Verify connectivity to the Composio API."""
    client = await get_composio_client()

    try:
        await client.toolkits.list()

        logger.info("Composio API connection verified.")
        return True

    except Exception:
        logger.exception("Failed to reach Composio API")
        raise


async def close_composio_client() -> None:
    """Close the shared Composio client and reset its reference."""
    global _client

    async with _client_lock:
        client = _client
        _client = None

    if client is None:
        return

    # Try closing the SDK client first, then its underlying HTTP client.
    targets = [
        client,
        getattr(client, "client", None),
    ]

    for target in targets:
        if target is None:
            continue

        for method_name in ("aclose", "close"):
            closer = getattr(target, method_name, None)

            if not callable(closer):
                continue

            try:
                result = closer()

                if inspect.isawaitable(result):
                    await result

                logger.info(
                    "Composio client closed using %s.%s",
                    type(target).__name__,
                    method_name,
                )
                return

            except Exception:
                logger.exception(
                    "Failed to close Composio client using %s.%s",
                    type(target).__name__,
                    method_name,
                )
                return

    logger.warning(
        "No supported close method found on Composio client."
    )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    async def main():
        try:
            await check_composio_connection()
        finally:
            await close_composio_client()

    asyncio.run(main())

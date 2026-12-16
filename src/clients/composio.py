import os
import asyncio
import logging

from composio import AsyncComposio

logger = logging.getLogger(__name__)

COMPOSIO_API_KEY = os.getenv("COMPOSIO_API_KEY")


def _create_composio_client() -> AsyncComposio:
    """Build the async Composio client. Fails fast if the API key is missing."""
    if not COMPOSIO_API_KEY:
        raise RuntimeError("COMPOSIO_API_KEY must be set.")

    client = AsyncComposio(api_key=COMPOSIO_API_KEY)
    logger.info("AsyncComposio client initialized successfully.")
    return client


# Single shared client instance
composio_client: AsyncComposio = _create_composio_client()


def get_composio_client() -> AsyncComposio:
    """Return the shared AsyncComposio client."""
    return composio_client


async def check_composio_connection() -> bool:
    """
    Verify the client can actually talk to the Composio API.
    No asyncio.to_thread needed: AsyncComposio methods are native coroutines.
    """
    try:
        # Use a lightweight read call and await it directly.
        # Pick one supported by your installed SDK version, e.g.:
        await composio_client.toolkits.list()   # or connected_accounts.list(), etc.

        logger.info("Composio API connection verified.")
        return True

    except Exception:
        logger.exception("Failed to reach Composio API")
        raise

async def close_composio_client() -> None:
    """Close the shared client and release its HTTP connections. Safe to call twice."""
    global _client
    client, _client = _client, None  # reset first so a failed close can't leave a stale client
    if client is None:
        return

    # Try the client itself, then the underlying HTTP client (verify names in your SDK version).
    for target in (client, getattr(client, "client", None)):
        if target is None:
            continue
        for name in ("aclose", "close"):
            closer = getattr(target, name, None)
            if callable(closer):
                try:
                    result = closer()
                    if inspect.isawaitable(result):
                        await result
                    logger.info("AsyncComposio client closed via %s.%s", type(target).__name__, name)
                    return
                except Exception:
                    logger.exception("Error while closing Composio client")
                    return

    logger.warning("No close method found on Composio client; nothing to release.")


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(check_composio_connection())
'''
Usage:
    # Print the link and wait for you to finish OAuth
    python3 -m src.cli.composio_authorization --toolkit googlecalendar --user-id user_123

    # Just print the link
    python3 -m src.cli.composio_authorization --toolkit github --user-id user_123 --no-wait

    # With callback and alias, debug output
    python3 -m src.cli.composio_authorization --toolkit gmail --user-id user_123 --callback-url https://myapp.com/callback --alias work -v
'''

import argparse
import asyncio
import logging
import sys
from typing import Any

from src.clients.composio import close_composio_client, get_composio_client

logger = logging.getLogger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Start a Composio authorization flow and print the Connect Link."
    )
    parser.add_argument("--toolkit", required=True, help="Toolkit slug, e.g. gmail, github")
    parser.add_argument("--user-id", required=True, help="Your app's user identifier")
    parser.add_argument("--callback-url", help="Where to redirect after OAuth completes")
    parser.add_argument("--alias", help="Optional label for this connected account")
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="Only print the URL; don't wait for OAuth completion",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=120,
        help="Seconds to wait for OAuth completion (default: 120)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Enable debug logging")
    return parser.parse_args()


async def run(args: argparse.Namespace) -> int:
    client = await get_composio_client()

    # Only pass optional args that were provided.
    kwargs: dict[str, Any] = {}
    if args.callback_url:
        kwargs["callback_url"] = args.callback_url
    if args.alias:
        kwargs["alias"] = args.alias

    session = await client.create(user_id=args.user_id, manage_connections=False)
    connection_request = await session.authorize(args.toolkit, **kwargs)

    print(f"\nToolkit:  {args.toolkit}")
    print(f"User ID:  {args.user_id}")
    print(f"Connect Link (open in your browser):\n\n  {connection_request.redirect_url}\n")

    connection_id = getattr(connection_request, "id", None)  # verify attr name
    if connection_id:
        print(f"Connection ID: {connection_id}")

    if args.no_wait:
        return 0

    print(f"Waiting up to {args.timeout:.0f}s for authorization to complete...")
    try:
        connected_account = await connection_request.wait_for_connection(
            timeout=args.timeout  # verify: seconds vs milliseconds in your SDK version
        )
    except asyncio.TimeoutError:
        print("Timed out waiting for authorization.", file=sys.stderr)
        return 2

    status = getattr(connected_account, "status", "ACTIVE")
    print(f"Connected. Status: {status}")
    return 0


async def main() -> int:
    args = parse_args()
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        return await run(args)
    except KeyboardInterrupt:
        print("\nCancelled.", file=sys.stderr)
        return 130
    except Exception as exc:
        logger.debug("Authorization failed", exc_info=True)
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await close_composio_client()


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
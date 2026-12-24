import asyncio
import logging
import sys

logger = logging.getLogger(__name__)


async def main() -> None:
    if len(sys.argv) < 2:
        logger.error(
            "Missing command. Usage: python -m worker.worker "
            "<module> [arguments...]"
        )
        sys.exit(1)

    module = sys.argv[1]
    arguments = sys.argv[2:]

    logger.info("Executing module: %s", module)
    logger.info("Arguments: %s", arguments)

    # Import the requested CLI module dynamically.
    from importlib import import_module

    try:
        cli_module = import_module(module)
    except ImportError:
        logger.exception("Could not import module: %s", module)
        sys.exit(1)

    command = getattr(cli_module, "main", None)

    if command is None:
        logger.error("Module '%s' does not expose a main() function.", module)
        sys.exit(1)

    # Forward arguments to the CLI argument parser.
    sys.argv = [module, *arguments]

    result = command()

    if asyncio.iscoroutine(result):
        await result


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Execution interrupted.")
        sys.exit(130)
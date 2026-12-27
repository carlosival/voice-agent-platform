import asyncio
import importlib
import inspect
import logging
import sys

logger = logging.getLogger(__name__)


async def main():
    if len(sys.argv) < 2:
        raise SystemExit(
            "Usage: python admin_runner.py <module> [arguments...]"
        )

    module_name = sys.argv[1]
    arguments = sys.argv[2:]

    module = importlib.import_module(module_name)

    cli_main = getattr(module, "main", None)

    if not callable(cli_main):
        raise SystemExit(f"{module_name} does not expose main()")

    sys.argv = [module_name, *arguments]

    result = cli_main()

    if inspect.isawaitable(result):
        await result


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
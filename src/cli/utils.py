from pathlib import Path
import json, argparse

def load_json(value: str, argument_name: str) -> dict[str, Any]:
    """
    Load a JSON object from either:
    - An inline JSON string
    - A JSON file path
    """

    path = Path(value)

    if path.is_file():
        try:
            content = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(
                f"Cannot read {argument_name} file '{path}': {exc}"
            ) from exc
    else:
        content = value

    try:
        result = json.loads(content)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Invalid JSON for {argument_name}: {exc}"
        ) from exc

    if not isinstance(result, dict):
        raise ValueError(
            f"{argument_name} must contain a JSON object."
        )

    return result

def parse_json(value: str, argument_name: str) -> dict[str, Any]:
    try:
        result = json.loads(value)
    except json.JSONDecodeError as exc:
        raise argparse.ArgumentTypeError(
            f"Invalid JSON for {argument_name}: {exc}"
        ) from exc

    if not isinstance(result, dict):
        raise argparse.ArgumentTypeError(
            f"{argument_name} must be a JSON object."
        )

    return result

def load_content(value: str) -> str:
    """
    Load prompt content from either:
    - An inline string
    - A text file path
    """

    path = Path(value)

    if path.is_file():
        try:
            return path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ValueError(
                f"Cannot read prompt file '{path}': {exc}"
            ) from exc

    return value

def get_content(args: argparse.Namespace) -> str:
    if args.content is not None:
        return args.content

    if not args.content_file.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {args.content_file}"
        )

    return args.content_file.read_text(encoding="utf-8")
import copy, re, hashlib, json
from datetime import datetime, timezone
from typing import Any, Optional
from src.utils import schema_to_dict, merge_dict, deep_merge
from jsonschema import Draft202012Validator, ValidationError, FormatChecker, SchemaError
from pathlib import Path
from uuid import UUID

'''
    Builder is responsable to serialize AGENT ORM object to JSON Schema Version.X
    JSON Schema will be use in Workers through deps providers to Provide the ExecContext and run the workflows.
'''

checker = FormatChecker(formats=["date-time", "date"])

original_datetime = checker.checkers["date-time"][0]
original_date = checker.checkers["date"][0]


@checker.checks("date-time", raises=ValueError)
def check_datetime(value):
    if value == "now":
        return True
    return original_datetime(value)


@checker.checks("date", raises=ValueError)
def check_date(value):
    if value == "now":
        return True
    return original_date(value)


# ---------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------

def _as_dict(value: Any, field_name: str) -> dict:
    if value is None:
        return {}

    if not isinstance(value, dict):
        raise AgentConfigError(
            f"{field_name} must be a JSON object."
        )

    return copy.deepcopy(value)


def _json_safe(value: Any) -> Any:
    if isinstance(value, UUID):
        return str(value)

    if isinstance(value, datetime):
        return value.isoformat()

    if isinstance(value, dict):
        return {
            str(key): _json_safe(item)
            for key, item in value.items()
        }

    if isinstance(value, (list, tuple)):
        return [_json_safe(item) for item in value]

    return value


# ---------------------------------------------------------------------
# JSON Schema validation
# ---------------------------------------------------------------------

def validate_json_against_schema(
    data: Any,
    schema: dict,
    field_name: str,
) -> None:

    if not isinstance(schema, dict):
        raise AgentConfigError(
            f"{field_name}: schema must be a JSON object."
        )

    try:
        Draft202012Validator.check_schema(schema)

        validator = Draft202012Validator(
            schema,
            format_checker=checker,
        )

        errors = sorted(
            validator.iter_errors(data),
            key=lambda error: list(error.absolute_path),
        )

        if errors:
            details = []

            for error in errors:
                path = ".".join(
                    str(part)
                    for part in error.absolute_path
                ) or "<root>"

                details.append(
                    f"{path}: {error.message}"
                )

            raise AgentConfigError(
                f"Invalid {field_name}:\n"
                + "\n".join(details)
            )

    except SchemaError as exc:
        raise AgentConfigError(
            f"Invalid schema for {field_name}: {exc.message}"
        ) from exc

# ---------------------------------------------------------------------
# Tool configuration validation
# ---------------------------------------------------------------------

def validate_tool_overrides(
    tool_overrides: dict,
    agent_tools: list,
) -> dict:
    """
    Validate user-specific tool configurations.

    tool_overrides:
        {
            "tool_uuid": {
                "configuration": "value"
            }
        }

    agent_tools:
        AgentToolAssociation ORM objects.

    The schema is stored in AgentToolAssociation.config_schema.
    The tool definition is stored in Tool.
    """

    tool_associations = {}

    for association in agent_tools:

        if not association.enabled:
            continue

        tool_id = str(association.tool_id)

        tool_associations[tool_id] = association

    validated_tools = {}
    errors = []

    for raw_tool_id, tool_config in tool_overrides.items():

        # Validate and normalize UUID.
        try:
            tool_id = str(UUID(raw_tool_id))
        except (ValueError, TypeError, AttributeError):
            errors.append(
                f"Invalid tool UUID: {raw_tool_id}"
            )
            continue

        association = tool_associations.get(tool_id)

        if association is None:
            errors.append(
                f"Tool {tool_id} is not associated with this agent "
                "or is disabled."
            )
            continue

        if association.tool is None:
            errors.append(
                f"Tool {tool_id}: Tool relationship is missing."
            )
            continue

        tool = association.tool

        try:
            config = _as_dict(
                tool_config,
                f"Tool '{tool.name}' configuration",
            )

            config_schema = _as_dict(
                association.config_schema,
                f"Tool '{tool.name}' configuration schema",
            )

            validate_json_against_schema(
                data=config,
                schema=config_schema,
                field_name=f"Tool '{tool.name}' configuration",
            )

            validated_tools[tool_id] = {
                "id": tool_id,
                "name": tool.name,
                "description": tool.description,
                "parameters": copy.deepcopy(
                    tool.input_schema or {}
                ),
                "output_schema": copy.deepcopy(
                    tool.output_schema or {}
                ),
                "config": config,
            }

        except AgentConfigError as exc:
            errors.append(str(exc))

    if errors:
        raise AgentConfigError(
            "Tool configuration validation failed:\n"
            + "\n".join(errors)
        )

    return validated_tools


SCHEMA_VERSION = 1


EXPECTED_ROOT_KEYS = {"schema_version", "meta", "access", "models", "prompt", "input","state", "tools","custom"}
SECRET_HINTS = ("api_key", "apikey", "secret", "password", "token")


class AgentConfigError(Exception):
    """The agent can't be run as configured (missing required value, duplicate tool...)."""


def _deep_merge(base: dict, override: dict) -> dict:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged




def _json_type_ok(value: Any, t: Any) -> bool:
    if t is None:
        return True
    if isinstance(t, list):
        return any(_json_type_ok(value, x) for x in t)
    if t == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if t == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    py = {"string": str, "boolean": bool, "object": dict, "array": list}.get(t)
    return py is None or isinstance(value, py)



def build_agent_config(assoc) -> dict[str, Any]:
    agent = assoc.agent
    pk_id = assoc.public_key_id
    pv = agent.prompt_version
    state = pv.state
    override = _as_dict(assoc.custom_config_override, "Custom configuration override")
   
    runtime_override = _as_dict(override.get("runtime"), "Runtime configuration")

    # -------------------------------------------------------------
    # Models
    # -------------------------------------------------------------

    models = _as_dict(runtime_override.get("models"), "Runtime models")

    models_schema = _as_dict(agent.models_schema, "Agent models schema")

    validate_json_against_schema(
        data=models,
        schema=models_schema,
        field_name="Runtime models",
    )
    
    # -------------------------------------------------------------
    # Environment variables
    # -------------------------------------------------------------

    env_vars = _as_dict(
        runtime_override.get("env_vars"),
        "Runtime environment variables",
    )

    env_vars_schema = _as_dict(
        agent.env_vars_schema,
        "Agent environment variables schema",
    )

    validate_json_against_schema(
        data=env_vars,
        schema=env_vars_schema,
        field_name="Runtime environment variables",
    )


    # -------------------------------------------------------------
    # Tools
    # -------------------------------------------------------------

    tool_overrides = _as_dict(
        runtime_override.get("tools"),
        "Runtime tools",
    )

    tools = validate_tool_overrides(
        tool_overrides=tool_overrides,
        agent_tools=agent.agent_tools,
    )

    # -------------------------------------------------------------
    # Check enabled tools without supplied configurations
    # -------------------------------------------------------------

    for association in agent.agent_tools:

        if not association.enabled:
            continue

        tool_id = str(association.tool_id)

        if tool_id not in tools:
            raise AgentConfigError(
                f"Enabled tool '{association.tool.name}' "
                f"({tool_id}) has no configuration in runtime.tools."
            )

    # ---- state schema the LLM tracks at runtime ---------
    
    state_schema = _as_dict(state.state_schema, "State Schema")
    
    state_init_values = schema_to_dict(state_schema)
    
    # ---- input: values for prompt.input_schema -------------------------
    input_values = _as_dict(runtime_override.get("input"), "Prompt template values")

    input_schema = agent.prompt_version.input_schema
    
    validate_json_against_schema(
        data=input_values,
        schema=input_schema,
        field_name="input",
    )
    
   
    # -----------------------------------------------------------------------
    # Prompt and state serialization
    # -----------------------------------------------------------------------

    prompt = {
        "id": str(pv.id),
        "version": pv.version,
        "template": pv.content,
        "template_engine": pv.template_engine,
        "strategy": pv.strategy,
        "input_schema": input_schema,
        "output_schema": pv.output_schema
    }

    state_config = {
        "id": str(state.id),
        "value": state_init_values,
        "schema": state_schema,
    }

    # ---- assemble ------------------------------------------------------
    body = {
        "schema_version": SCHEMA_VERSION,
        "access": {
            "tier": assoc.tier,
            "regions": list(assoc.region),
            "allowed_domains": list(assoc.allowed_domains),
        },
        "models": models,
        "prompt": prompt,
        "input": input_values,
        "state": state_config,
        "tools": tools,
        "custom": env_vars,
    }
    config_hash = hashlib.sha256(
        json.dumps(body, sort_keys=True, default=str).encode()
    ).hexdigest()[:16]

    return {
        "meta": {
            "agent_id": str(agent.id),
            "pk_id": str(pk_id),
            "name": agent.name,
            "strategy": agent.strategy,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "config_hash": config_hash,
        },
        **body,
    }


def validate_agent_config(
    config: dict,
    schema_path: str | None = None,
) -> dict:

    base_dir = Path(__file__).resolve().parent

    schema_file = (
        Path(schema_path)
        if schema_path
        else base_dir / "agent_schema.json"
    )

    if not schema_file.is_absolute():
        schema_file = base_dir / schema_file

    schema = json.loads(
        schema_file.read_text(encoding="utf-8")
    )

    Draft202012Validator.check_schema(schema)

    validator = Draft202012Validator(
        schema,
        format_checker=checker,
    )

    errors = sorted(
        validator.iter_errors(config),
        key=lambda e: list(map(str, e.absolute_path))
    )

    if errors:
        details = [
            f"{'.'.join(map(str, e.absolute_path))}: {e.message}"
            for e in errors
        ]

        raise ValueError(
            "Invalid agent configuration:\n" + "\n".join(details)
        )

    return config


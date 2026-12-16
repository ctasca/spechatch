"""Validated dot-path inspection and mutation operations for spechatch.project.yml."""

from __future__ import annotations

import copy
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypeGuard, Union, get_args, get_origin

import yaml
from pydantic import BaseModel, ValidationError

from spechatch.config import (
    ConfigError,
    ProjectConfig,
    load_project_config,
    render_project_config_yaml,
)


@dataclass(frozen=True)
class ConfigMutationResult:
    """Result of a validated mutation against spechatch.project.yml."""

    path: Path
    key: str
    previous: Any
    current: Any
    changed: bool
    dry_run: bool


@dataclass(frozen=True)
class ConfigValidationResult:
    """Result of validating spechatch.project.yml (schema + unknown keys)."""

    path: Path
    valid: bool
    project: str | None
    errors: list[str]
    unknown_keys: list[str]


def parse_dot_path(key: str) -> list[str]:
    """Split and validate a dot-separated configuration key path."""
    cleaned = key.strip()
    if not cleaned:
        raise ConfigError("Configuration key path cannot be empty.")
    segments = [seg.strip() for seg in cleaned.split(".")]
    if any(not seg for seg in segments):
        raise ConfigError(f"Invalid configuration key path '{key}': empty segment.")
    return segments


def _unwrap_optional(annotation: Any) -> Any:
    """Unwrap T | None / Optional[T] to T when there is a single non-None branch."""
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType):
        non_none = [arg for arg in get_args(annotation) if arg is not type(None)]
        if len(non_none) == 1:
            return non_none[0]
    return annotation


def _is_model_type(tp: Any) -> TypeGuard[type[BaseModel]]:
    return isinstance(tp, type) and issubclass(tp, BaseModel)


def _model_field_lookup(model_cls: type[BaseModel]) -> dict[str, tuple[str, Any]]:
    """Map accepted segment names (field name + alias) -> (canonical_yaml_key, annotation)."""
    mapping: dict[str, tuple[str, Any]] = {}
    for field_name, field_info in model_cls.model_fields.items():
        yaml_key = field_info.alias or field_name
        mapping[field_name] = (yaml_key, field_info.annotation)
        if field_info.alias:
            mapping[field_info.alias] = (yaml_key, field_info.annotation)
    return mapping


def _valid_model_keys(model_cls: type[BaseModel]) -> list[str]:
    return sorted({info.alias or name for name, info in model_cls.model_fields.items()})


def list_config_schema_keys(
    model_cls: type[BaseModel] = ProjectConfig,
    *,
    prefix: str = "",
) -> list[str]:
    """Recursively enumerate all canonical dot-path keys declared in `ProjectConfig`."""
    keys: list[str] = []
    for name, field_info in model_cls.model_fields.items():
        yaml_key = field_info.alias or name
        full_key = f"{prefix}.{yaml_key}" if prefix else yaml_key
        keys.append(full_key)
        unwrapped = _unwrap_optional(field_info.annotation)
        if _is_model_type(unwrapped):
            keys.extend(list_config_schema_keys(unwrapped, prefix=full_key))
    return sorted(set(keys))


def find_unknown_keys(
    raw_data: dict[str, Any],
    model_cls: type[BaseModel] = ProjectConfig,
    *,
    prefix: str = "",
) -> list[str]:
    """Recursively find keys in raw YAML data that do not match any Pydantic model field."""
    unknown: list[str] = []
    lookup = _model_field_lookup(model_cls)

    for key, val in raw_data.items():
        if not isinstance(key, str):
            continue
        full_key = f"{prefix}.{key}" if prefix else key
        if key not in lookup:
            unknown.append(full_key)
            continue

        _, annotation = lookup[key]
        unwrapped = _unwrap_optional(annotation)

        if _is_model_type(unwrapped) and isinstance(val, dict):
            unknown.extend(find_unknown_keys(val, unwrapped, prefix=full_key))
            continue

        origin = get_origin(unwrapped)
        if origin is dict and isinstance(val, dict):
            args = get_args(unwrapped)
            val_type = _unwrap_optional(args[1]) if len(args) >= 2 else Any
            if _is_model_type(val_type):
                for sub_key, sub_val in val.items():
                    if isinstance(sub_val, dict):
                        unknown.extend(
                            find_unknown_keys(sub_val, val_type, prefix=f"{full_key}.{sub_key}")
                        )
        elif origin is list and isinstance(val, list):
            args = get_args(unwrapped)
            item_type = _unwrap_optional(args[0]) if args else Any
            if _is_model_type(item_type):
                for idx, item in enumerate(val):
                    if isinstance(item, dict):
                        unknown.extend(
                            find_unknown_keys(item, item_type, prefix=f"{full_key}[{idx}]")
                        )

    return unknown


def resolve_schema_path(
    segments: list[str],
    model_cls: type[BaseModel] = ProjectConfig,
) -> tuple[list[str], Any, bool]:
    """Validate a dotted path against ProjectConfig's schema.

    Returns (canonical_yaml_segments, leaf_annotation, parent_is_dynamic_dict).
    Raises ConfigError with valid sibling keys if a fixed model segment is unknown.
    """
    current_type: Any = model_cls
    canonical_segments: list[str] = []
    parent_is_dynamic_dict = False

    for idx, seg in enumerate(segments):
        unwrapped = _unwrap_optional(current_type)
        prefix = ".".join(segments[:idx])

        if _is_model_type(unwrapped):
            lookup = _model_field_lookup(unwrapped)
            if seg not in lookup:
                valid = ", ".join(_valid_model_keys(unwrapped))
                where = f" under '{prefix}'" if prefix else ""
                raise ConfigError(f"Unknown configuration key '{seg}'{where}. Valid keys: {valid}")
            yaml_key, next_type = lookup[seg]
            canonical_segments.append(yaml_key)
            current_type = next_type
            parent_is_dynamic_dict = False
            continue

        origin = get_origin(unwrapped)
        if origin is dict:
            args = get_args(unwrapped)
            val_type = args[1] if len(args) >= 2 else Any
            canonical_segments.append(seg)
            current_type = val_type
            parent_is_dynamic_dict = True
            continue

        raise ConfigError(
            f"Cannot traverse '{seg}' under '{prefix}': '{prefix}' is not a mapping or model."
        )

    return canonical_segments, current_type, parent_is_dynamic_dict


def coerce_cli_value(raw_value: str, expected_annotation: Any) -> Any:
    """Coerce a CLI string value according to the expected Pydantic field annotation."""
    unwrapped = _unwrap_optional(expected_annotation)
    origin = get_origin(unwrapped)

    # Explicit null handling for optional fields
    if raw_value.strip().lower() in ("null", "none", "~"):
        outer_origin = get_origin(expected_annotation)
        if outer_origin in (Union, types.UnionType) and type(None) in get_args(expected_annotation):
            return None

    # List fields accept YAML/JSON list syntax OR comma-separated values
    if origin is list:
        stripped = raw_value.strip()
        if stripped.startswith("["):
            try:
                parsed = yaml.safe_load(stripped)
            except yaml.YAMLError as exc:
                raise ConfigError(f"Invalid list value '{raw_value}': {exc}") from exc
            if not isinstance(parsed, list):
                raise ConfigError(f"Expected a list value, got {type(parsed).__name__}.")
            return parsed
        if not stripped:
            return []
        return [item.strip() for item in stripped.split(",") if item.strip()]

    # Explicit bool coercion
    if unwrapped is bool:
        low = raw_value.strip().lower()
        if low in ("true", "yes", "1", "on"):
            return True
        if low in ("false", "no", "0", "off"):
            return False
        raise ConfigError(f"Invalid boolean value '{raw_value}'. Expected true or false.")

    # Explicit int coercion
    if unwrapped is int:
        try:
            return int(raw_value.strip())
        except ValueError as exc:
            raise ConfigError(f"Invalid integer value '{raw_value}'.") from exc

    # String or Literal[str, ...] — keep exact string
    if unwrapped is str or origin is Literal:
        return raw_value

    # Dict / model / Any — parse as YAML so JSON/YAML objects work smoothly
    try:
        return yaml.safe_load(raw_value)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML value '{raw_value}': {exc}") from exc


def _load_raw_mapping(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(
            f"Configuration file not found: {path}. Run 'spechatch init' to create one."
        )
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(f"Failed to read configuration file {path}: {exc}") from exc
    try:
        data: Any = yaml.safe_load(raw_text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ConfigError(f"Configuration file {path} must contain a YAML mapping at the root.")
    return data


def _read_nested(data: dict[str, Any], segments: list[str]) -> tuple[bool, Any]:
    curr: Any = data
    for seg in segments:
        if not isinstance(curr, dict) or seg not in curr:
            return False, None
        curr = curr[seg]
    return True, curr


def _set_nested(data: dict[str, Any], segments: list[str], value: Any) -> None:
    curr: dict[str, Any] = data
    for seg in segments[:-1]:
        nxt = curr.get(seg)
        if nxt is None:
            nxt = {}
            curr[seg] = nxt
        if not isinstance(nxt, dict):
            raise ConfigError(f"Cannot set nested key under non-mapping segment '{seg}'.")
        curr = nxt
    curr[segments[-1]] = value


def _delete_nested(data: dict[str, Any], segments: list[str]) -> bool:
    curr: Any = data
    for seg in segments[:-1]:
        if not isinstance(curr, dict) or seg not in curr:
            return False
        curr = curr[seg]
    if isinstance(curr, dict) and segments[-1] in curr:
        del curr[segments[-1]]
        return True
    return False


def get_config_value(config: ProjectConfig, key: str) -> Any:
    """Resolve and return the effective value at dot-path `key` from a validated ProjectConfig."""
    segments = parse_dot_path(key)
    canonical_segments, _, _ = resolve_schema_path(segments)
    dumped = config.model_dump(mode="json", by_alias=True, exclude_none=False)
    found, value = _read_nested(dumped, canonical_segments)
    if not found:
        raise ConfigError(f"Configuration key '{key}' is not set.")
    return value


def set_config_value(
    path: Path,
    key: str,
    raw_value: str,
    *,
    dry_run: bool = False,
) -> ConfigMutationResult:
    """Validate and set a dot-path key in spechatch.project.yml."""
    segments = parse_dot_path(key)
    canonical_segments, leaf_type, _ = resolve_schema_path(segments)
    coerced = coerce_cli_value(raw_value, leaf_type)

    existing_cfg = load_project_config(path)
    existing_dumped = existing_cfg.model_dump(mode="json", by_alias=True, exclude_none=True)
    _, previous = _read_nested(existing_dumped, canonical_segments)

    candidate = copy.deepcopy(existing_dumped)
    _set_nested(candidate, canonical_segments, coerced)

    try:
        validated = ProjectConfig.model_validate(candidate)
    except ValidationError as exc:
        raise ConfigError(f"Validation failed for '{key}':\n{exc}") from exc

    new_dumped = validated.model_dump(mode="json", by_alias=True, exclude_none=True)
    _, current = _read_nested(new_dumped, canonical_segments)
    changed = previous != current

    if not dry_run and changed:
        path.write_text(render_project_config_yaml(validated), encoding="utf-8")

    return ConfigMutationResult(
        path=path,
        key=".".join(canonical_segments),
        previous=previous,
        current=current,
        changed=changed,
        dry_run=dry_run,
    )


def _mutate_list_values(
    path: Path,
    key: str,
    values: list[str],
    *,
    mode: Literal["add", "remove"],
    dry_run: bool = False,
) -> ConfigMutationResult:
    if not values:
        raise ConfigError(f"Provide at least one value to {mode}.")

    segments = parse_dot_path(key)
    canonical_segments, leaf_type, _ = resolve_schema_path(segments)
    unwrapped = _unwrap_optional(leaf_type)
    if get_origin(unwrapped) is not list:
        raise ConfigError(f"Configuration key '{key}' is not a list; use 'spechatch config set'.")

    existing_cfg = load_project_config(path)
    existing_dumped = existing_cfg.model_dump(mode="json", by_alias=True, exclude_none=True)
    _, prev_val = _read_nested(existing_dumped, canonical_segments)
    previous_list = list(prev_val) if isinstance(prev_val, list) else []

    updated_list = list(previous_list)
    if mode == "add":
        for item in values:
            if item not in updated_list:
                updated_list.append(item)
    else:
        to_remove = set(values)
        updated_list = [item for item in updated_list if item not in to_remove]

    candidate = copy.deepcopy(existing_dumped)
    _set_nested(candidate, canonical_segments, updated_list)

    try:
        validated = ProjectConfig.model_validate(candidate)
    except ValidationError as exc:
        raise ConfigError(f"Validation failed for '{key}':\n{exc}") from exc

    new_dumped = validated.model_dump(mode="json", by_alias=True, exclude_none=True)
    _, current = _read_nested(new_dumped, canonical_segments)
    changed = previous_list != current

    if not dry_run and changed:
        path.write_text(render_project_config_yaml(validated), encoding="utf-8")

    return ConfigMutationResult(
        path=path,
        key=".".join(canonical_segments),
        previous=previous_list,
        current=current,
        changed=changed,
        dry_run=dry_run,
    )


def add_config_list_values(
    path: Path,
    key: str,
    values: list[str],
    *,
    dry_run: bool = False,
) -> ConfigMutationResult:
    """Idempotently append unique values to a list-typed key in spechatch.project.yml."""
    return _mutate_list_values(path, key, values, mode="add", dry_run=dry_run)


def remove_config_list_values(
    path: Path,
    key: str,
    values: list[str],
    *,
    dry_run: bool = False,
) -> ConfigMutationResult:
    """Remove matching values from a list-typed key in spechatch.project.yml."""
    return _mutate_list_values(path, key, values, mode="remove", dry_run=dry_run)


def unset_config_value(
    path: Path,
    key: str,
    *,
    dry_run: bool = False,
) -> ConfigMutationResult:
    """Remove a dynamic map entry or reset an optional field to its schema default."""
    segments = parse_dot_path(key)
    canonical_segments, _, parent_is_dynamic_dict = resolve_schema_path(segments)

    existing_cfg = load_project_config(path)
    existing_dumped = existing_cfg.model_dump(mode="json", by_alias=True, exclude_none=True)
    found, previous = _read_nested(existing_dumped, canonical_segments)
    if parent_is_dynamic_dict and not found:
        raise ConfigError(f"Configuration key '{key}' is not set.")

    candidate = copy.deepcopy(existing_dumped)
    _delete_nested(candidate, canonical_segments)

    try:
        validated = ProjectConfig.model_validate(candidate)
    except ValidationError as exc:
        raise ConfigError(f"Cannot unset required configuration key '{key}':\n{exc}") from exc

    new_dumped = validated.model_dump(mode="json", by_alias=True, exclude_none=True)
    _, current = _read_nested(new_dumped, canonical_segments)
    changed = found and (previous != current or parent_is_dynamic_dict)

    if not dry_run and changed:
        path.write_text(render_project_config_yaml(validated), encoding="utf-8")

    return ConfigMutationResult(
        path=path,
        key=".".join(canonical_segments),
        previous=previous,
        current=current,
        changed=changed,
        dry_run=dry_run,
    )


def validate_config_file(path: Path) -> ConfigValidationResult:
    """Validate spechatch.project.yml against ProjectConfig and report unknown keys."""
    try:
        raw_data = _load_raw_mapping(path)
    except ConfigError as exc:
        return ConfigValidationResult(
            path=path,
            valid=False,
            project=None,
            errors=[str(exc)],
            unknown_keys=[],
        )

    unknown_keys = find_unknown_keys(raw_data)
    errors: list[str] = []
    project_name: str | None = None
    try:
        cfg = ProjectConfig.model_validate(raw_data)
        project_name = cfg.project
    except ValidationError as exc:
        errors.append(str(exc))

    valid = not errors and not unknown_keys
    return ConfigValidationResult(
        path=path,
        valid=valid,
        project=project_name,
        errors=errors,
        unknown_keys=unknown_keys,
    )

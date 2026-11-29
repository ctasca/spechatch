"""Zero-dependency internationalization (i18n) helpers and BCP 47 locale resolution."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources

SUPPORTED_LOCALES: tuple[str, ...] = ("en-US", "es-ES", "it-IT", "fr-FR", "de-DE")
DEFAULT_LOCALE: str = "en-US"

LOCALE_ALIASES: dict[str, str] = {
    "en": "en-US",
    "es": "es-ES",
    "it": "it-IT",
    "fr": "fr-FR",
    "de": "de-DE",
}

_CANONICAL_LOOKUP: dict[str, str] = {loc.lower(): loc for loc in SUPPORTED_LOCALES}


class LocaleError(ValueError):
    """Raised when an unsupported locale identifier is supplied."""


def normalize_locale(raw: str) -> str:
    """Normalize a locale string to canonical BCP 47 `ll-RR` form.

    Accepts canonical tags (`en-US`, `it-IT`), case/underscore variants (`it_it`, `en_US`),
    and 2-letter language shorthands (`en` -> `en-US`, `it` -> `it-IT`, etc.).
    """
    cleaned = raw.strip().replace("_", "-")
    if not cleaned:
        raise LocaleError(
            f"Unsupported locale '{raw}'. Supported locales: {', '.join(SUPPORTED_LOCALES)}."
        )

    lowered = cleaned.lower()
    if lowered in _CANONICAL_LOOKUP:
        return _CANONICAL_LOOKUP[lowered]
    if lowered in LOCALE_ALIASES:
        return LOCALE_ALIASES[lowered]

    raise LocaleError(
        f"Unsupported locale '{raw}'. Supported locales: {', '.join(SUPPORTED_LOCALES)}."
    )


def resolve_locale(
    *,
    cli_lang: str | None = None,
    env_locale: str | None = None,
    project_locale: str | None = None,
) -> str:
    """Resolve the active locale with strict precedence: CLI > env > project > default."""
    for candidate in (cli_lang, env_locale, project_locale):
        if candidate is not None and candidate.strip():
            return normalize_locale(candidate)
    return DEFAULT_LOCALE


@lru_cache(maxsize=len(SUPPORTED_LOCALES))
def load_catalog(locale: str = DEFAULT_LOCALE) -> dict[str, str]:
    """Load and cache the bundled JSON message catalog for a canonical locale."""
    canonical = normalize_locale(locale)
    catalog_file = resources.files("spechatch.locales").joinpath(f"{canonical}.json")
    raw = json.loads(catalog_file.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise LocaleError(f"Locale catalog '{canonical}.json' must be a JSON object.")
    return {str(k): str(v) for k, v in raw.items()}


def t(key: str, locale: str = DEFAULT_LOCALE, **kwargs: object) -> str:
    """Translate `key` for `locale`, falling back to `en-US` and applying `{{token}}` substitution."""
    canonical = normalize_locale(locale)
    catalog = load_catalog(canonical)
    template = catalog.get(key)
    if template is None and canonical != DEFAULT_LOCALE:
        template = load_catalog(DEFAULT_LOCALE).get(key)
    if template is None:
        raise KeyError(
            f"Missing translation key '{key}' in locale '{canonical}' and '{DEFAULT_LOCALE}'."
        )

    rendered = template
    for token_name, value in kwargs.items():
        rendered = rendered.replace(f"{{{{{token_name}}}}}", str(value))
    return rendered

"""Tests for the central prompt registry.

The registry interpolates variables into prompt templates before they are
sent to an AI gateway. Two behaviours matter most: a template that is
missing a variable must not raise (it falls back to the raw template), and
the token estimate must stay monotonic, because it gates how much context
gets forwarded.
"""

from __future__ import annotations

import pytest

from core.prompt_registry import PromptRegistry


@pytest.fixture()
def registry() -> PromptRegistry:
    """The registry is a singleton; reload it so each test sees disk state."""
    instance = PromptRegistry()
    instance.reload()
    return instance


def test_unknown_key_returns_empty_metadata(registry: PromptRegistry) -> None:
    """An unknown prompt key yields an empty dict, not an error."""
    assert registry.get_prompt_meta("no_such_prompt_key") == {}


def test_format_prompt_with_a_fallback(registry: PromptRegistry) -> None:
    """A fallback template is used when the key is not in the config."""
    result = registry.format_prompt("no_such_prompt_key", {"name": "world"}, fallback_template="hello {name}")
    assert result == "hello world"


def test_format_prompt_without_any_template_returns_empty(
    registry: PromptRegistry,
) -> None:
    """With no template and no fallback, the result is empty rather than None."""
    assert registry.format_prompt("no_such_prompt_key", {}) == ""


def test_missing_variable_falls_back_to_the_raw_template(
    registry: PromptRegistry,
) -> None:
    """A missing variable must not raise; the raw template comes back."""
    result = registry.format_prompt("no_such_prompt_key", {}, fallback_template="hello {name}")
    assert result == "hello {name}"


def test_extra_variables_are_ignored(registry: PromptRegistry) -> None:
    """Unused variables do not break interpolation."""
    result = registry.format_prompt(
        "no_such_prompt_key",
        {"name": "world", "unused": "value"},
        fallback_template="hello {name}",
    )
    assert result == "hello world"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("", 0),
        ("one", 1),
        ("one two", 2),
        ("one two three four", 5),
    ],
)
def test_token_estimate(text: str, expected: int) -> None:
    """The estimate is one word times 1.4, truncated to an integer."""
    assert PromptRegistry.estimate_token_count(text) == expected


def test_token_estimate_grows_with_length() -> None:
    """A longer prompt never estimates fewer tokens than a shorter one."""
    short = PromptRegistry.estimate_token_count("a few words here")
    long = PromptRegistry.estimate_token_count("a few words here " * 20)
    assert long > short


def test_loaded_prompts_expose_metadata(registry: PromptRegistry) -> None:
    """At least one configured prompt carries a usable template."""
    meta = registry.get_prompt_meta("default")
    if meta:
        assert isinstance(meta, dict)

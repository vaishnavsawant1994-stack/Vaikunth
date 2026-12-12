from backend.local_model_router import (
    LocalModelSelection,
    select_local_model,
)


def tag(name, size_gib, capabilities=None):
    item = {"name": name, "size": int(size_gib * 1024**3)}
    if capabilities is not None:
        item["capabilities"] = capabilities
    return item


def test_selection_is_deterministic_independent_of_tag_order():
    models = [
        tag("small:latest", 1, ["completion"]),
        tag("large:latest", 3, ["tools"]),
        tag("medium:latest", 2, ["completion"]),
    ]
    available_ram = 8 * 1024**3

    first = select_local_model(models, free_ram_bytes=available_ram)
    second = select_local_model(list(reversed(models)), free_ram_bytes=available_ram)

    assert first == second
    assert first == LocalModelSelection(
        "large:latest", 6.5 * 1024**3, "general", False
    )


def test_equal_size_selection_uses_stable_lexical_tie_break():
    models = [tag("zeta:latest", 2), tag("alpha:latest", 2)]

    selected = select_local_model(
        models, free_ram_bytes=8 * 1024**3
    )

    assert selected is not None
    assert selected.model == "alpha:latest"


def test_installed_resource_eligible_preference_wins():
    models = [tag("small:latest", 1), tag("preferred:latest", 2)]

    selected = select_local_model(
        models,
        free_ram_bytes=8 * 1024**3,
        preferred_model="preferred",
    )

    assert selected is not None
    assert selected.model == "preferred:latest"
    assert selected.preferred is True


def test_resource_ineligible_preference_falls_back_to_eligible_model():
    models = [tag("too-large:latest", 8), tag("fits:latest", 2)]

    selected = select_local_model(
        models,
        free_ram_bytes=8 * 1024**3,
        preferred_model="too-large:latest",
    )

    assert selected is not None
    assert selected.model == "fits:latest"
    assert selected.preferred is False


def test_coding_cues_prefer_code_specialist_within_budget():
    models = [
        tag("general:latest", 4, ["completion"]),
        tag("qwen2.5-coder:7b", 3, ["completion"]),
    ]

    selected = select_local_model(
        models,
        prompt="Debug this Python function and explain the stack trace.",
        free_ram_bytes=10 * 1024**3,
    )

    assert selected is not None
    assert selected.model == "qwen2.5-coder:7b"
    assert selected.task == "coding"


def test_general_task_prefers_general_model_over_larger_code_specialist():
    models = [
        tag("general:latest", 2, ["completion"]),
        tag("deepseek-coder:latest", 4, ["completion"]),
    ]

    selected = select_local_model(
        models,
        prompt="Summarize the main idea in this paragraph.",
        free_ram_bytes=10 * 1024**3,
    )

    assert selected is not None
    assert selected.model == "general:latest"
    assert selected.task == "general"


def test_models_over_conservative_free_ram_budget_are_rejected():
    selected = select_local_model(
        [tag("six-gib:latest", 6, ["completion"])],
        free_ram_bytes=10 * 1024**3,
    )

    # 1.5 x 6 GiB plus the 2 GiB operating reserve exceeds 10 GiB.
    assert selected is None


def test_malformed_and_embedding_only_capabilities_are_rejected():
    models = [
        tag("string-capability:latest", 1, "completion"),
        tag("mixed-capability:latest", 1, ["completion", 9]),
        {"name": "null-capability:latest", "size": 1024**3, "capabilities": None},
        tag("empty-capabilities:latest", 1, []),
        tag("embedding-only:latest", 1, ["embedding"]),
        tag("valid:latest", 1, ["completion"]),
    ]

    selected = select_local_model(models, free_ram_bytes=8 * 1024**3)

    assert selected is not None
    assert selected.model == "valid:latest"


def test_legacy_tag_without_capabilities_remains_eligible():
    selected = select_local_model(
        [tag("legacy:latest", 1)], free_ram_bytes=8 * 1024**3
    )

    assert selected is not None
    assert selected.model == "legacy:latest"


def test_no_candidate_without_size_or_with_invalid_ram_returns_no_selection():
    assert select_local_model(
        [{"name": "unknown-size:latest", "capabilities": ["completion"]}],
        free_ram_bytes=8 * 1024**3,
    ) is None
    assert select_local_model(
        [tag("candidate:latest", 1)], free_ram_bytes=-1
    ) is None
    assert select_local_model(
        [tag("candidate:latest", 1)], free_ram_bytes=True
    ) is None
    assert select_local_model(None, free_ram_bytes=8 * 1024**3) is None

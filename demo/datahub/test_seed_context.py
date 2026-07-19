from seed_context import build_entities


def test_seed_contains_required_business_assets() -> None:
    entities = build_entities()
    names = {entity.name for entity in entities}

    assert {
        "Executive Revenue Dashboard",
        "Customer Insights Dashboard",
        "Customer Segmentation Model",
    } <= names
    assert sum(entity.kind == "dashboard" for entity in entities) == 2
    assert sum(entity.kind == "mlModel" for entity in entities) == 1


def test_seed_uses_deterministic_training_run() -> None:
    entities = build_entities()

    assert any(
        entity.name == "lineageguard-customer-segmentation-training"
        and entity.kind == "dataProcessInstance"
        for entity in entities
    )

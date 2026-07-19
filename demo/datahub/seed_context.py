"""Idempotently seed the Northstar hero metadata graph in local DataHub."""

from __future__ import annotations

from dataclasses import dataclass

from datahub.emitter.mce_builder import (
    make_assertion_urn,
    make_dataset_urn,
    make_schema_field_urn,
    make_tag_urn,
    make_user_urn,
)
from datahub.emitter.mcp import MetadataChangeProposalWrapper
from datahub.emitter.rest_emitter import DataHubRestEmitter
from datahub.metadata.schema_classes import (
    AssertionInfoClass,
    AssertionKeyClass,
    AssertionSourceClass,
    AssertionSourceTypeClass,
    AssertionStdOperatorClass,
    AssertionTypeClass,
    AuditStampClass,
    DataProcessInstanceInputClass,
    DataProcessInstancePropertiesClass,
    DataProcessTypeClass,
    DatasetAssertionInfoClass,
    DatasetAssertionScopeClass,
    EdgeClass,
    GlobalTagsClass,
    OwnerClass,
    OwnershipClass,
    OwnershipTypeClass,
    TagAssociationClass,
)
from datahub.metadata.urns import DataProcessInstanceUrn
from datahub.sdk import Chart, Dashboard, DataHubClient, Dataset
from datahub.sdk.mlmodel import MLModel
from datahub.sdk.mlmodelgroup import MLModelGroup


@dataclass(frozen=True)
class SeedEntity:
    name: str
    kind: str


TRAINING_RUN_ID = "lineageguard-customer-segmentation-training"
TRAINING_RUN_URN = DataProcessInstanceUrn(TRAINING_RUN_ID)
DATA_OWNER = "datahub"


def build_entities() -> list[SeedEntity]:
    """Describe the deterministic business graph without performing network writes."""
    return [
        SeedEntity("northstar.analytics.daily_revenue", "dataset"),
        SeedEntity("northstar.analytics.customer_lifetime_value", "dataset"),
        SeedEntity("northstar_revenue", "chart"),
        SeedEntity("Executive Revenue Dashboard", "dashboard"),
        SeedEntity("Customer Insights Dashboard", "dashboard"),
        SeedEntity("Northstar Customer Models", "mlModelGroup"),
        SeedEntity("Customer Segmentation Model", "mlModel"),
        SeedEntity(TRAINING_RUN_ID, "dataProcessInstance"),
        SeedEntity("northstar.analytics.lineageguard_acceptance_target", "dataset"),
    ]


def _emit(emitter: DataHubRestEmitter, urn: str, aspect: object) -> None:
    emitter.emit(MetadataChangeProposalWrapper(entityUrn=urn, aspect=aspect))


def _emit_governance(
    emitter: DataHubRestEmitter, urn: str, *, critical: bool = False
) -> None:
    _emit(
        emitter,
        urn,
        OwnershipClass(
            owners=[
                OwnerClass(
                    owner=make_user_urn(DATA_OWNER),
                    type=OwnershipTypeClass.DATAOWNER,
                )
            ]
        ),
    )
    if critical:
        _emit(
            emitter,
            urn,
            GlobalTagsClass(tags=[TagAssociationClass(tag=make_tag_urn("Critical"))]),
        )


def _emit_not_null_assertion(
    emitter: DataHubRestEmitter,
    *,
    assertion_id: str,
    dataset_urn: str,
    field_path: str,
    description: str,
) -> str:
    assertion_urn = make_assertion_urn(assertion_id)
    _emit(emitter, assertion_urn, AssertionKeyClass(assertionId=assertion_id))
    _emit(
        emitter,
        assertion_urn,
        AssertionInfoClass(
            type=AssertionTypeClass.DATASET,
            datasetAssertion=DatasetAssertionInfoClass(
                dataset=dataset_urn,
                scope=DatasetAssertionScopeClass.DATASET_COLUMN,
                operator=AssertionStdOperatorClass.NOT_NULL,
                fields=[make_schema_field_urn(dataset_urn, field_path)],
            ),
            source=AssertionSourceClass(type=AssertionSourceTypeClass.NATIVE),
            description=description,
        ),
    )
    return assertion_urn


def emit() -> None:
    """Upsert Northstar dashboard, ML, governance, and assertion metadata."""
    client = DataHubClient.from_env()
    emitter = DataHubRestEmitter(gms_server="http://localhost:8080")

    revenue = Dataset(name="northstar.analytics.daily_revenue", platform="postgres")
    lifetime_value = Dataset(
        name="northstar.analytics.customer_lifetime_value", platform="postgres"
    )
    revenue_chart = Chart(
        name="northstar_revenue",
        platform="looker",
        description="Daily Northstar revenue.",
        input_datasets=[revenue.urn],
    )
    revenue_dashboard = Dashboard(
        name="executive_revenue",
        platform="looker",
        display_name="Executive Revenue Dashboard",
        description="Executive Revenue Dashboard",
        charts=[revenue_chart.urn],
        input_datasets=[revenue.urn],
    )
    insights_dashboard = Dashboard(
        name="customer_insights",
        platform="looker",
        display_name="Customer Insights Dashboard",
        description="Customer Insights Dashboard",
        input_datasets=[lifetime_value.urn],
    )
    model_group = MLModelGroup(
        id="northstar-customer-models",
        name="Northstar Customer Models",
        platform="mlflow",
        description="Customer analytics models.",
    )
    model = MLModel(
        id="customer-segmentation",
        name="Customer Segmentation Model",
        platform="mlflow",
        model_group=model_group.urn,
        training_jobs=[TRAINING_RUN_URN],
        description="Customer segmentation model trained on customer lifetime value.",
    )
    acceptance_target = Dataset(
        name="northstar.analytics.lineageguard_acceptance_target",
        platform="postgres",
        description="Isolated target for LineageGuard live MCP mutation acceptance only.",
    )

    for entity in [
        revenue_chart,
        revenue_dashboard,
        insights_dashboard,
        model_group,
        model,
        acceptance_target,
    ]:
        client.entities.upsert(entity)

    _emit(
        emitter,
        str(TRAINING_RUN_URN),
        DataProcessInstancePropertiesClass(
            name=TRAINING_RUN_ID,
            created=AuditStampClass(time=0, actor=make_user_urn(DATA_OWNER)),
            type=DataProcessTypeClass.BATCH_AD_HOC,
        ),
    )
    _emit(
        emitter,
        str(TRAINING_RUN_URN),
        DataProcessInstanceInputClass(
            inputs=[str(lifetime_value.urn)],
            inputEdges=[EdgeClass(destinationUrn=str(lifetime_value.urn))],
        ),
    )

    for urn in [
        revenue.urn,
        lifetime_value.urn,
        revenue_chart.urn,
        revenue_dashboard.urn,
        insights_dashboard.urn,
        model_group.urn,
        model.urn,
    ]:
        _emit_governance(emitter, str(urn), critical=urn == revenue_dashboard.urn)

    _emit_not_null_assertion(
        emitter,
        assertion_id="northstar-daily-revenue-not-null-revenue",
        dataset_urn=str(revenue.urn),
        field_path="revenue",
        description="Northstar daily revenue must contain a revenue value.",
    )
    _emit_not_null_assertion(
        emitter,
        assertion_id="northstar-ltv-not-null-customer-id",
        dataset_urn=str(lifetime_value.urn),
        field_path="customer_id",
        description="Northstar customer lifetime value must contain a customer id.",
    )


if __name__ == "__main__":
    emit()

"""Deny by default: every GraphQL root field states who may call it."""

import pytest

from src.schema.mutation_schema import Mutation
from src.schema.permissions import IsAdmin
from src.schema.query_schema import Query
from src.schema.subscription_schema import Subscription

pytestmark = pytest.mark.unit

#: The only root fields an anonymous client may call (用户系统设计.md §4.5).
PUBLIC_FIELDS = {"me", "login"}


def _root_fields():
    for root in (Query, Mutation, Subscription):
        yield from root.__strawberry_definition__.fields


def _field(name: str):
    return next(f for f in _root_fields() if f.name == name)


def test_every_root_field_declares_a_permission_or_is_public():
    """
    Given the schema the app serves
    When every field of Query, Mutation and Subscription is inspected
    Then each one has at least one permission class
    Or its name is in the explicit public allow-list {me, login}
    """
    unguarded = sorted(
        f.name for f in _root_fields()
        if not f.permission_classes and f.name not in PUBLIC_FIELDS
    )

    assert unguarded == [], f"root fields without a permission: {unguarded}"


def test_public_fields_exist():
    """
    Given the public allow-list {me, login}
    When the schema's root fields are listed
    Then both are among them, so the allow-list cannot silently cover a renamed field
    """
    assert PUBLIC_FIELDS <= {f.name for f in _root_fields()}


@pytest.mark.parametrize("field", [
    # A representative of each table row in 用户系统设计.md §4.5 that must stay admin-only.
    "browseDirectory", "getMigrationTasks", "updateVideoMetadata", "deleteVideo",
    "createDirectory", "createMigrationTask", "batchUpdateSubscription", "migrationBatchProgress",
])
def test_admin_fields_require_an_admin(field):
    """
    Given the schema the app serves
    When the root field <field> is inspected
    Then IsAdmin is among its permission classes
    """
    assert IsAdmin in _field(field).permission_classes

from typing import AsyncGenerator

import strawberry

from src.features.browsing import browsing_resolver
from src.features.migration import migration_resolver

from src.schema.utils.permissions import IsAdmin
from src.schema.types.fileBrowse_type import (
    BatchOperationStatus,
    VideosBatchOperationInput,
)
from src.schema.types.migration_type import (
    MigrationActionInput,
    MigrationProgress,
)

@strawberry.type
class Subscription:
    @strawberry.subscription(permission_classes=[IsAdmin])
    async def batchUpdateSubscription(
        self, info: strawberry.Info, input: VideosBatchOperationInput
    ) -> AsyncGenerator[BatchOperationStatus, None]:
        async for status in browsing_resolver.resolve_batch_operations(input=input, update=True, info=info):
            yield status

    @strawberry.subscription(permission_classes=[IsAdmin])
    async def batchDeleteSubscription(
        self, info: strawberry.Info, input: VideosBatchOperationInput
    ) -> AsyncGenerator[BatchOperationStatus, None]:
        async for status in browsing_resolver.resolve_batch_operations(input=input, update=False, info=info):
            yield status

    @strawberry.subscription(permission_classes=[IsAdmin])
    async def migrationProgress(
        self, info: strawberry.Info, input: MigrationActionInput
    ) -> AsyncGenerator[MigrationProgress, None]:
        async for event in migration_resolver.resolve_migration_progress(input=input, info=info):
            yield event

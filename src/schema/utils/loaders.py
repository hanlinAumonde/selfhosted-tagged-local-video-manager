from strawberry.dataloader import DataLoader
import strawberry

from src.context import ContextEnum, get_context_value
from src.features.library.services.library_service import LibraryService
from src.schema.utils.permissions import require_user

# Stored in the request's context beside the services, so every Video of one response
# shares it; not a ContextEnum member because nothing injects it.
_LOVED_LOADER = "loved_loader"


async def is_loved_by_requester(info: strawberry.Info, video_id: str) -> bool:
    """
    Whether the requesting user loved a video, batched with every other video of the response.

    Only a query that asks for ``loved`` pays for the lookup, and a list of videos still
    costs one query.

    :param info: The field's strawberry info; the request's user is read from it.
    :type info: strawberry.Info
    :param video_id: The video's id, as a string.
    :type video_id: str
    :rtype: bool
    """
    loader = info.context.get(_LOVED_LOADER)
    if loader is None:
        # No cache: a WebSocket's context lives as long as the connection, and a mark read
        # once must not outlive a later setVideoLoved.
        loader = DataLoader(load_fn=lambda ids: _load_loved(info, ids), cache=False)
        info.context[_LOVED_LOADER] = loader
    return await loader.load(video_id)


async def _load_loved(info: strawberry.Info, video_ids: list[str]) -> list[bool]:
    library: LibraryService = get_context_value(info, ContextEnum.LIBRARY_SERVICE)
    user = await require_user(info)
    loved = await library.loved_among(user.id, video_ids)
    return [video_id in loved for video_id in video_ids]

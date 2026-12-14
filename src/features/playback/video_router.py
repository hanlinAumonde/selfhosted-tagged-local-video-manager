from fastapi import APIRouter, Depends, Request

from src.context import RequestAuthDep, ThumbnailServiceDep, VideoStreamServiceDep
from src.errors import NotAuthenticatedError


async def require_login(auth: RequestAuthDep) -> None:
    """
    Refuse a request that carries no live session; any role may pass.

    :param auth: Who the request is from.
    :type auth: RequestAuth
    :raises NotAuthenticatedError: The request is anonymous or its session has ended.
    :raises AuthUnavailableError: The session store did not answer.
    """
    if await auth.user() is None:
        raise NotAuthenticatedError()


router = APIRouter(prefix="/video", dependencies=[Depends(require_login)])

@router.get("/stream/{video_id}")
async def stream_video(video_id: str, request: Request, video_stream_service: VideoStreamServiceDep):
    return await video_stream_service.video_stream_resolver(video_id, request)

@router.get("/thumbnail")
async def get_thumbnail(thumbnailServiceDep: ThumbnailServiceDep, video_id: str):
    return await thumbnailServiceDep.get_thumbnail(video_id)

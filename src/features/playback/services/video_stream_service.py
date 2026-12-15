from typing import AsyncGenerator

from fastapi import Request, status
from fastapi.responses import StreamingResponse

from src.constants.media import BROWSER_MIME_TYPES, TRANSCODED_MIME_TYPE
from src.constants.storage import STREAM_CHUNK_SIZE
from src.logger import get_logger
from src.errors import InvalidRangeError, VideoFileNotFoundError, VideoNotFoundError

from src.features.catalog.models.video_model import VideoModel

from src.platform.media.ffmpeg_service import FFmpegService
from src.platform.storage.absolute_path import AbsolutePath
from src.platform.storage.base_resource_handler import BaseResourceHandler
from src.platform.storage.resource_handler_service import ResourceHandlerService

logger = get_logger("video_stream_resolver")


class VideoStreamService:

    def __init__(self, resourceHandlerService: ResourceHandlerService, ffmpegService: FFmpegService):
        self.resourceHandlerService = resourceHandlerService
        self.ffmpegService = ffmpegService

    async def video_stream_resolver(self, 
                                    video_id: str, 
                                    request: Request) -> StreamingResponse:
        """
        Handles video streaming requests and supports Range requests (for drag-and-drop playback in Video.js).
        For non-browser-supported formats, transcodes to MP4 on-the-fly using ffmpeg.

        :param video_id: The ID of the video to stream.
        :type video_id: str
        :param request: The incoming HTTP request, used to access headers for Range requests.
        :type request: Request
        :return: A StreamingResponse that streams the video content to the client.
        :rtype: StreamingResponse
        """
        video = await VideoModel.get(video_id)
        if not video:
            raise VideoNotFoundError(video_id)

        handler, video_fs_path = self._locate(video)
        # One round-trip answers both "is it there" and "how big is it": on S3 each of
        # those used to be its own request, on every Range request a player sends.
        file_info = await handler.stat(video_fs_path)
        if file_info is None:
            raise VideoFileNotFoundError(video.path)

        ext = handler.get_file_extension(video_fs_path).lower()

        # Non-browser-supported formats: transcode to MP4 on-the-fly
        if ext not in BROWSER_MIME_TYPES:
            return await self._stream_transcoded(handler, video_fs_path)

        # Browser-supported formats: direct streaming with Range support
        file_size = file_info.size
        range_header = request.headers.get("Range")

        if range_header:
            # bytes=start-end
            byte_range = range_header.replace("bytes=", "").split("-")
            start = int(byte_range[0]) if byte_range[0] else 0
            end = int(byte_range[1]) if byte_range[1] else file_size - 1

            # Ensure the scope is valid
            if start >= file_size or end >= file_size:
                raise InvalidRangeError(file_size)

            content_length = end - start + 1

            return StreamingResponse(
                self._iter_file_chunks(video_id, handler, video_fs_path, STREAM_CHUNK_SIZE, start, content_length),
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                headers={
                    "Content-Range": f"bytes {start}-{end}/{file_size}",
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(content_length),
                    "Content-Type": self.get_video_mime_type(video_fs_path, handler),
                },
                media_type=self.get_video_mime_type(video_fs_path, handler)
            )

        else:
            return StreamingResponse(
                self._iter_file_chunks(video_id, handler, video_fs_path, STREAM_CHUNK_SIZE, 0, int(file_size)),
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(file_size),
                    "Content-Type": self.get_video_mime_type(video_fs_path, handler),
                },
                media_type=self.get_video_mime_type(video_fs_path, handler)
            )

    async def _stream_transcoded(self, 
                                 handler: BaseResourceHandler, 
                                 video_fs_path: str) -> StreamingResponse:
        """
        Transcode video to fragmented MP4 on-the-fly using ffmpeg and stream the output.
        Range requests are not supported for transcoded streams.

        :param handler: The resource handler to read the video file
        :type handler: BaseResourceHandler
        :param video_fs_path: The file system path to the video file
        :type video_fs_path: str
        :return: A StreamingResponse for the transcoded video
        :rtype: StreamingResponse
        """
        return StreamingResponse(
            self.ffmpegService.transcode_to_mp4_stream(handler, video_fs_path),
            media_type=TRANSCODED_MIME_TYPE,
            headers={"Content-Type": TRANSCODED_MIME_TYPE},
        )

    async def _iter_file_chunks(self, 
                                video_id: str,
                                handler: BaseResourceHandler, 
                                path: str,
                                chunk_size: int, 
                                start: int, 
                                content_length: int) -> AsyncGenerator[bytes, None]:
        """
        Asynchronously read a file in chunks and yield the bytes for streaming.

        A response can outlive the file it started on: a migration may move the video
        and delete the original while a player is still reading. Each chunk opens the
        file afresh, so a failed read asks the record where the video is now and carries
        on from the same offset there; the bytes are the same, only their home changed.

        :param video_id: The video being streamed, to find it again if it moves.
        :type video_id: str
        :param handler: The resource handler to read the file
        :type handler: BaseResourceHandler
        :param path: The file system path to the video file
        :type path: str
        :param chunk_size: The size of each chunk to read in bytes
        :type chunk_size: int
        :param start: The starting byte offset to read from
        :type start: int
        :param content_length: The total number of bytes to read
        :type content_length: int
        :return: An asynchronous generator yielding chunks of file data
        :rtype: AsyncGenerator[bytes, None]
        :raises Exception: The storage's error, when the read fails and the record does
            not point anywhere else.
        """
        remaining = content_length
        offset = start
        while remaining > 0:
            read_size = min(chunk_size, remaining)
            try:
                chunk = await handler.read_file_chunk(path, offset, read_size)
            except Exception:
                moved = await self._moved_location(video_id, handler, path)
                if moved is None:
                    raise
                handler, path = moved
                logger.info(f"Video {video_id} moved mid-stream; reading on from {path}")
                chunk = await handler.read_file_chunk(path, offset, read_size)
            if not chunk:
                break
            offset += len(chunk)
            remaining -= len(chunk)
            yield chunk

    def _locate(self, video: VideoModel) -> tuple[BaseResourceHandler, str]:
        handler = self.resourceHandlerService.get_handler(video.category)
        fs_path = AbsolutePath.from_existing_path(
            path=video.path,
            category=video.category,
            handler=handler
        ).FS_format_path()
        return handler, fs_path

    async def _moved_location(self,
                              video_id: str,
                              handler: BaseResourceHandler,
                              path: str) -> tuple[BaseResourceHandler, str] | None:
        """Where the record now places the video, or None if that is still ``path``."""
        video = await VideoModel.get(video_id)
        if video is None:
            return None
        located = self._locate(video)
        return None if located == (handler, path) else located

    def get_video_mime_type(self, file_path: str, handler: BaseResourceHandler) -> str:
        """
        Returns the correct MIME type based on the file extension.

        :param file_path: The file system path to the video file
        :type file_path: str
        :param handler: The resource handler to get the file extension
        :type handler: BaseResourceHandler
        :return: The MIME type for the video file
        :rtype: str
        """
        ext = handler.get_file_extension(file_path).lower()
        return BROWSER_MIME_TYPES.get(ext, TRANSCODED_MIME_TYPE)

import asyncio
import posixpath
from typing import Any, AsyncIterator, Callable
import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from src.config import get_settings
from src.config import S3HandlerConfig

from src.platform.storage.base_resource_handler import BaseResourceHandler
from src.platform.storage.handler_build_spec import HandlerBuildSpec
from src.platform.storage.file_info import FileInfo

#: Error codes S3-compatible servers use for "nothing at that key". HEAD carries no body,
#: so it can only report the bare status code.
_NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}


def _is_not_found(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") in _NOT_FOUND_CODES


def _key_name(key: str) -> str:
    return key.rstrip("/").rsplit("/", 1)[-1]


def _object_info(obj: dict) -> FileInfo:
    """A listed object. A key ending in "/" is a directory marker, not a file."""
    key = obj["Key"]
    if key.endswith("/"):
        return FileInfo(name=_key_name(key), path=key, is_dir=True)
    return FileInfo(
        name=_key_name(key),
        path=key,
        is_dir=False,
        size=obj["Size"],
        mtime=obj["LastModified"].timestamp(),
    )


class S3ResourceHandler(BaseResourceHandler):
    """Resource handler for S3-compatible object storage (MinIO, RustFS, etc.)."""

    # S3 key prefix of video objects
    VIDEO_PREFIX = "videos"

    storage_type = "s3"

    # A multipart upload changes nothing at its key until it is completed.
    writes_atomically = True

    #: Bytes per part of a server-side copy. Each part is one request, so this bounds how
    #: long a request runs and how long a cancel waits; S3 allows no less than 5 MB.
    COPY_PART_SIZE = 16 * 1024 * 1024

    #: Bytes per part of a multipart upload; S3 refuses any part but the last below 5 MB.
    UPLOAD_PART_SIZE = 5 * 1024 * 1024

    #: Seconds the client waits for a response before retrying.
    READ_TIMEOUT = 10
    CONNECT_TIMEOUT = 5

    #: Seconds a pre-signed URL handed to ffmpeg stays valid. It must outlast the
    #: longest transcode, which reads from the URL until the stream ends.
    PRESIGNED_URL_EXPIRY = 3600

    @classmethod
    def from_config(cls, spec: HandlerBuildSpec) -> "S3ResourceHandler":
        return cls(spec.category, spec.pseudo_paths, spec.config.mounts)

    def __init__(
        self,
        category: str,
        pseudo_paths: dict[str, str],
        handler_configs: dict[str, S3HandlerConfig],
    ):
        """
        :param category: Category name (e.g. "S3-resource")
        :param pseudo_paths: {pseudo_name: prefix_path} from resource_paths
        :param handler_configs: {pseudo_name: S3HandlerConfig} from handler_config
        """
        self._category = category
        self._pseudo_paths = pseudo_paths
        self._configs = handler_configs
        # Low-level clients only: boto3 documents clients as thread-safe and resources as
        # not, and every request here runs on a worker thread.
        self._clients: dict[str, Any] = {}
        self._bucket_names: dict[str, str] = {}

        for pseudo_name, config in handler_configs.items():
            self._clients[pseudo_name] = boto3.client(
                "s3",
                endpoint_url=config.endpoint_url,
                aws_access_key_id=config.access_key,
                aws_secret_access_key=config.secret_key,
                region_name=config.region or "us-east-1",
                config=Config(
                    signature_version='s3v4',
                    #s3={'addressing_style': 'path'},
                    connect_timeout=self.CONNECT_TIMEOUT,
                    read_timeout=self.READ_TIMEOUT,
                    retries={
                        "total_max_attempts": 3,
                        "max_attempts": 3,
                        "mode":"standard"
                    }
                )
            )
            self._bucket_names[pseudo_name] = config.bucket

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get_pseudo_name_from_key(self, key: str) -> tuple[str, str]:
        """
        Extract pseudo_name and remaining path from an S3 key.

        Key format: "{prefix}/{pseudo_name}/{relative_path}"
        e.g. "videos/Resource-1/action/movie.mp4" → ("Resource-1", "action/movie.mp4")
        """
        parts = key.split("/", 2)
        if len(parts) < 2:
            raise ValueError(f"Invalid S3 key format: {key}")
        pseudo_name = parts[1]
        relative = parts[2] if len(parts) > 2 else ""
        return pseudo_name, relative

    def _target(self, key: str) -> tuple[Any, str]:
        """The client and bucket name serving an S3 key."""
        pseudo_name, _ = self._get_pseudo_name_from_key(key)
        if pseudo_name not in self._clients:
            raise ValueError(
                f"No S3 client configured for pseudo_name '{pseudo_name}' "
                f"in category '{self._category}'"
            )
        return self._clients[pseudo_name], self._bucket_names[pseudo_name]

    def _build_video_key(self, pseudo_name: str, relative_path: str) -> str:
        """Build S3 key for a video file."""
        return posixpath.join(self.VIDEO_PREFIX, pseudo_name, relative_path)

    def _parse_logical_path(self, logical_path: str) -> tuple[str, str]:
        """
        Parse a DB logical path into (pseudo_name, relative_path).

        Logical path format: "{category}/{pseudo_name}/{relative_path}"
        e.g. "S3-resource/Resource-1/action/movie.mp4" → ("Resource-1", "action/movie.mp4")
        """
        if logical_path.startswith(self._category + "/"):
            logical_path = logical_path[len(self._category) + 1:]
        parts = logical_path.split("/", 1)
        pseudo_name = parts[0]
        relative = parts[1] if len(parts) > 1 else ""
        return pseudo_name, relative

    # ------------------------------------------------------------------
    # Path resolution
    # ------------------------------------------------------------------

    def resolve_path(self, category: str, pseudo_name: str | None, sub_path: str | None) -> str:
        if pseudo_name is None:
            return category

        if sub_path is None:
            return f"{category}/{pseudo_name}"
        return f"{category}/{pseudo_name}/{sub_path.lstrip('/')}"

    # ------------------------------------------------------------------
    # IO operations
    # ------------------------------------------------------------------

    async def list_directory(self, path: str) -> list[FileInfo]:
        """
        List one level of a "directory" (S3 prefix), e.g. "videos/Resource-1/action".

        Sub-directories come back as CommonPrefixes, whose paths keep their trailing "/".
        The directory's own marker object is not an entry of itself.
        """
        client, bucket = self._target(path)
        prefix = path.rstrip("/") + "/"

        def _list() -> list[FileInfo]:
            infos: list[FileInfo] = []
            paginator = client.get_paginator("list_objects_v2")
            for page in paginator.paginate(Bucket=bucket, Prefix=prefix, Delimiter="/"):
                for cp in page.get("CommonPrefixes", []):
                    infos.append(
                        FileInfo(name=_key_name(cp["Prefix"]), path=cp["Prefix"], is_dir=True)
                    )
                infos.extend(
                    _object_info(obj) for obj in page.get("Contents", []) if obj["Key"] != prefix
                )
            return infos

        return await asyncio.to_thread(_list)

    async def list_subdirectories(self, path: str) -> list[str]:
        client, bucket = self._target(path)
        prefix = path.rstrip("/") + "/"

        def _names() -> list[str]:
            paginator = client.get_paginator("list_objects_v2")
            return [
                _key_name(cp["Prefix"])
                for page in paginator.paginate(Bucket=bucket, Prefix=prefix, Delimiter="/")
                for cp in page.get("CommonPrefixes", [])
            ]

        return await asyncio.to_thread(_names)

    async def walk(self, path: str) -> AsyncIterator[list[FileInfo]]:
        """
        One batch per listing page of the whole prefix, listed flat — no Delimiter, so a
        request covers up to 1000 objects wherever they sit rather than one directory.

        A flat listing names no directories, except through the markers left by
        ``create_directory``; those are reported as directories, the root's own excepted.
        Directories that exist only because something lives under them are left for the
        caller to infer from the paths of what is reported.
        """
        client, bucket = self._target(path)
        prefix = path.rstrip("/") + "/"
        pages = iter(
            client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=prefix)
        )

        first = True
        while (page := await asyncio.to_thread(next, pages, None)) is not None:
            if first and page.get("KeyCount", 0) == 0:
                raise FileNotFoundError(f"S3 prefix holds nothing: {prefix}")
            first = False
            batch = [
                _object_info(obj) for obj in page.get("Contents", []) if obj["Key"] != prefix
            ]
            if batch:
                yield batch

    def _head(self, path: str) -> FileInfo | None:
        client, bucket = self._target(path)
        try:
            head = client.head_object(Bucket=bucket, Key=path)
        except ClientError as e:
            if _is_not_found(e):
                return None
            raise
        return FileInfo(
            name=_key_name(path),
            path=path,
            is_dir=False,
            size=head["ContentLength"],
            mtime=head["LastModified"].timestamp(),
        )

    async def stat(self, path: str) -> FileInfo | None:
        return await asyncio.to_thread(self._head, path)

    async def delete_file(self, path: str) -> None:
        client, bucket = self._target(path)
        await asyncio.to_thread(client.delete_object, Bucket=bucket, Key=path)

    async def create_directory(self, path: str) -> None:
        """
        Object storage has no directories, so one zero-byte marker key stands in for it.
        Without the marker an empty "directory" would not exist at all: a prefix is only
        visible while something lives under it.
        """
        client, bucket = self._target(path)
        marker_key = path.rstrip("/") + "/"

        def _create() -> None:
            # Anything under the prefix means the name is taken as a directory; an object
            # at the bare key means it is taken as a file.
            listing = client.list_objects_v2(Bucket=bucket, Prefix=marker_key, MaxKeys=1)
            if listing.get("KeyCount", 0) > 0 or self._head(path) is not None:
                raise FileExistsError(f"S3 key already in use: {marker_key}")
            client.put_object(Bucket=bucket, Key=marker_key, Body=b"")

        await asyncio.to_thread(_create)

    def _is_directory_empty(self, path: str) -> bool:
        """
        Whether the marker object is the only thing under the prefix.

        Two keys are enough to answer it: the marker, plus the first thing that is not
        the marker.
        """
        client, bucket = self._target(path)
        marker_key = path.rstrip("/") + "/"
        listing = client.list_objects_v2(Bucket=bucket, Prefix=marker_key, MaxKeys=2)
        return all(obj["Key"] == marker_key for obj in listing.get("Contents", []))

    async def delete_directory(self, path: str) -> None:
        """
        Remove the marker object that stands in for this directory.

        There is nothing else to unlink: the prefix itself is not a thing, so once the
        marker goes the "directory" stops existing.
        """
        client, bucket = self._target(path)
        marker_key = path.rstrip("/") + "/"

        def _delete() -> None:
            if not self._is_directory_empty(path):
                raise OSError(f"S3 prefix is not empty: {marker_key}")
            client.delete_object(Bucket=bucket, Key=marker_key)

        await asyncio.to_thread(_delete)

    async def is_directory_empty(self, path: str) -> bool:
        return await asyncio.to_thread(self._is_directory_empty, path)

    # ------------------------------------------------------------------
    # File content read/write
    # ------------------------------------------------------------------

    async def read_file(self, path: str) -> bytes | None:
        client, bucket = self._target(path)

        def _read() -> bytes | None:
            try:
                response = client.get_object(Bucket=bucket, Key=path)
            except ClientError as e:
                if _is_not_found(e):
                    return None
                raise
            return response["Body"].read()

        return await asyncio.to_thread(_read)

    async def read_file_chunk(self, path: str, offset: int, length: int) -> bytes:
        client, bucket = self._target(path)
        range_header = f"bytes={offset}-{offset + length - 1}"

        def _read() -> bytes:
            return client.get_object(Bucket=bucket, Key=path, Range=range_header)["Body"].read()

        return await asyncio.to_thread(_read)

    async def write_file(self, path: str, data: bytes) -> None:
        client, bucket = self._target(path)
        await asyncio.to_thread(client.put_object, Bucket=bucket, Key=path, Body=data)

    async def write_file_streaming(self, path: str, data_stream: AsyncIterator[bytes]) -> int:
        client, bucket = self._target(path)

        mpu = await asyncio.to_thread(
            client.create_multipart_upload,
            Bucket=bucket,
            Key=path,
        )
        upload_id = mpu["UploadId"]

        parts: list[dict] = []
        part_number = 1
        total_written = 0
        buffer = bytearray()

        try:
            async for chunk in data_stream:
                buffer.extend(chunk)
                total_written += len(chunk)

                while len(buffer) >= self.UPLOAD_PART_SIZE:
                    part_data = bytes(buffer[:self.UPLOAD_PART_SIZE])
                    buffer = bytearray(buffer[self.UPLOAD_PART_SIZE:])

                    response = await asyncio.to_thread(
                        client.upload_part,
                        Bucket=bucket,
                        Key=path,
                        UploadId=upload_id,
                        PartNumber=part_number,
                        Body=part_data,
                    )
                    parts.append({"PartNumber": part_number, "ETag": response["ETag"]})
                    part_number += 1

            if buffer or not parts:
                response = await asyncio.to_thread(
                    client.upload_part,
                    Bucket=bucket,
                    Key=path,
                    UploadId=upload_id,
                    PartNumber=part_number,
                    Body=bytes(buffer),
                )
                parts.append({"PartNumber": part_number, "ETag": response["ETag"]})

            await asyncio.to_thread(
                client.complete_multipart_upload,
                Bucket=bucket,
                Key=path,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )

            return total_written

        # BaseException, not Exception: a worker shutdown arrives as CancelledError, and
        # parts left behind by an unaborted upload are invisible yet still billed.
        except BaseException:
            await asyncio.to_thread(
                client.abort_multipart_upload,
                Bucket=bucket,
                Key=path,
                UploadId=upload_id,
            )
            raise

    def _share_a_bucket(self, source: str, target: str) -> bool:
        source_mount, _ = self._get_pseudo_name_from_key(source)
        target_mount, _ = self._get_pseudo_name_from_key(target)
        source_config, target_config = self._configs[source_mount], self._configs[target_mount]
        return (
            source_config.endpoint_url == target_config.endpoint_url
            and source_config.bucket == target_config.bucket
        )

    async def copy_server_side(
        self, source: str, target: str, on_progress: Callable[[int], None]
    ) -> bool:
        """
        Copy an object to another key of the same bucket with UploadPartCopy.

        In parts rather than one CopyObject: that call is capped at 5 GB, and has to
        answer within the client's read timeout however large the object is.
        """
        if not self._share_a_bucket(source, target):
            return False

        info = await self.stat(source)
        if info is None:
            raise FileNotFoundError(source)
        size = int(info.size)
        if size == 0:
            # A part is asked for by byte range, and an empty object has none.
            return False

        client, bucket = self._target(target)
        mpu = await asyncio.to_thread(client.create_multipart_upload, Bucket=bucket, Key=target)
        upload_id = mpu["UploadId"]

        try:
            parts: list[dict] = []
            for part_number, start in enumerate(range(0, size, self.COPY_PART_SIZE), start=1):
                end = min(start + self.COPY_PART_SIZE, size)
                response = await asyncio.to_thread(
                    client.upload_part_copy,
                    Bucket=bucket,
                    Key=target,
                    UploadId=upload_id,
                    PartNumber=part_number,
                    CopySource={"Bucket": bucket, "Key": source},
                    CopySourceRange=f"bytes={start}-{end - 1}",
                )
                parts.append(
                    {"PartNumber": part_number, "ETag": response["CopyPartResult"]["ETag"]}
                )
                on_progress(end)

            await asyncio.to_thread(
                client.complete_multipart_upload,
                Bucket=bucket,
                Key=target,
                UploadId=upload_id,
                MultipartUpload={"Parts": parts},
            )
        except BaseException:
            await asyncio.to_thread(
                client.abort_multipart_upload, Bucket=bucket, Key=target, UploadId=upload_id
            )
            raise
        return True

    # ------------------------------------------------------------------
    # Path conversion
    # ------------------------------------------------------------------

    def convert_to_DB_format_path(self, path: str) -> str:
        """
        Convert path to DB logical format. Auto-detects input:
        - Logical path (starts with category): returns as-is
        - S3 key ("videos/Resource-1/..."): converts to logical

        A directory reaches this method in two shapes — a listing reports it as a
        CommonPrefix, which always ends in "/", while every other caller builds it as a
        plain key, which never does. The trailing slash is dropped so one directory has
        exactly one DB path: two spellings mean lookups keyed on this path (the
        user-created flag, a dir_metadata row, the parent walked out of ``dirname``) stop
        finding what the other spelling wrote.
        """
        path = path.rstrip("/")

        if path.startswith(self._category + "/"):
            return path
        pseudo_name, relative = self._get_pseudo_name_from_key(path)
        if relative:
            return f"{self._category}/{pseudo_name}/{relative}"
        return f"{self._category}/{pseudo_name}"

    def convert_to_FS_format_path(self, path: str) -> str:
        """
        Convert path to S3 key format. Auto-detects input:
        - Logical path (starts with category): converts to S3 key
        - S3 key (starts with VIDEO_PREFIX): returns as-is
        """
        if path.startswith(self.VIDEO_PREFIX + "/"):
            return path
        pseudo_name, relative = self._parse_logical_path(path)
        return self._build_video_key(pseudo_name, relative)

    def get_path_standard_format(self, path: str) -> str:
        """S3 keys always use forward slashes, normalize only."""
        return path.replace("\\", "/")

    # ------------------------------------------------------------------
    # External tool access
    # ------------------------------------------------------------------

    def get_ffmpeg_accessible_path(self, path: str) -> str | None:
        """Generate a pre-signed URL that ffmpeg can use as HTTP input."""
        try:
            client, bucket = self._target(path)
            return client.generate_presigned_url(
                "get_object",
                Params={"Bucket": bucket, "Key": path},
                ExpiresIn=self.PRESIGNED_URL_EXPIRY,
            )
        except Exception:
            return None

    # ------------------------------------------------------------------
    # File utilities (static)
    # ------------------------------------------------------------------

    @staticmethod
    def is_video_file(filename: str) -> bool:
        name = filename.rstrip("/").rsplit("/", 1)[-1]
        _, ext = posixpath.splitext(name.lower())
        return ext in get_settings().video_extensions

    @staticmethod
    def get_file_extension(filename: str) -> str:
        name = filename.rstrip("/").rsplit("/", 1)[-1]
        return posixpath.splitext(name)[1][1:]  # Exclude the dot

    @staticmethod
    def get_filename_without_extension(filename: str) -> str:
        name = filename.rstrip("/").rsplit("/", 1)[-1]
        return posixpath.splitext(name)[0]

    @staticmethod
    def join_path(*parts: str) -> str:
        return posixpath.join(*parts)

    @staticmethod
    def dirname(path: str) -> str:
        return posixpath.dirname(path)

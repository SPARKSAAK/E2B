from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from e2b.connection_config import Username
from e2b.exceptions import FileNotFoundException
from e2b.sandbox.filesystem.filesystem import EntryInfo, FileType
from e2b.sandbox.filesystem.path import _BaseSandboxPath

if TYPE_CHECKING:
    from e2b.sandbox_async.filesystem.filesystem import Filesystem


class AsyncSandboxPath(_BaseSandboxPath[Any]):
    """
    An asynchronous :class:`pathlib.Path`-style interface for interacting with
    files and directories inside an :class:`AsyncSandbox`.
    """

    def __init__(
        self,
        path: str | PurePosixPath | _BaseSandboxPath[Any],
        filesystem: Filesystem,
        user: Username | None = None,
    ) -> None:
        super().__init__(path, filesystem, user=user)
        self._fs: Filesystem = filesystem

    async def exists(self, request_timeout: float | None = None) -> bool:
        return await self._fs.exists(
            self.as_posix(), user=self._user, request_timeout=request_timeout
        )

    async def stat(self, request_timeout: float | None = None) -> EntryInfo:
        return await self._fs.get_info(
            self.as_posix(), user=self._user, request_timeout=request_timeout
        )

    async def is_dir(self, request_timeout: float | None = None) -> bool:
        try:
            info = await self.stat(request_timeout=request_timeout)
        except FileNotFoundException:
            return False
        return info.type == FileType.DIR or (
            info.type == FileType.SYMLINK and info.symlink_target_type == FileType.DIR
        )

    async def is_file(self, request_timeout: float | None = None) -> bool:
        try:
            info = await self.stat(request_timeout=request_timeout)
        except FileNotFoundException:
            return False
        return info.type == FileType.FILE or (
            info.type == FileType.SYMLINK and info.symlink_target_type == FileType.FILE
        )

    async def is_symlink(self, request_timeout: float | None = None) -> bool:
        try:
            info = await self.stat(request_timeout=request_timeout)
        except FileNotFoundException:
            return False
        return info.type == FileType.SYMLINK or info.symlink_target is not None

    async def readlink(self, request_timeout: float | None = None) -> AsyncSandboxPath:
        info = await self.stat(request_timeout=request_timeout)
        if not info.symlink_target:
            raise OSError(f"Not a symbolic link: {self}")
        target = PurePosixPath(info.symlink_target)
        if not target.is_absolute():
            target = self._path.parent / target
        return self._with_path(target)

    async def read_bytes(
        self, request_timeout: float | None = None, gzip: bool = False
    ) -> bytes:
        return bytes(
            await self._fs.read(
                self.as_posix(),
                format="bytes",
                user=self._user,
                request_timeout=request_timeout,
                gzip=gzip,
            )
        )

    async def read_text(
        self,
        encoding: str | None = None,
        errors: str | None = None,
        request_timeout: float | None = None,
        gzip: bool = False,
    ) -> str:
        if encoding is None and errors is None:
            return await self._fs.read(
                self.as_posix(),
                format="text",
                user=self._user,
                request_timeout=request_timeout,
                gzip=gzip,
            )
        raw = await self.read_bytes(request_timeout=request_timeout, gzip=gzip)
        return raw.decode(encoding or "utf-8", errors=errors or "strict")

    async def write_bytes(
        self,
        data: bytes | bytearray | memoryview,
        request_timeout: float | None = None,
        gzip: bool = False,
        metadata: dict[str, str] | None = None,
    ) -> int:
        payload = bytes(data)
        await self._fs.write(
            self.as_posix(),
            payload,
            user=self._user,
            request_timeout=request_timeout,
            gzip=gzip,
            metadata=metadata,
        )
        return len(payload)

    async def write_text(
        self,
        data: str,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
        request_timeout: float | None = None,
        gzip: bool = False,
        metadata: dict[str, str] | None = None,
    ) -> int:
        if newline is not None:
            data = data.replace("\n", newline)
        payload: str | bytes = (
            data
            if encoding is None and errors is None
            else data.encode(encoding or "utf-8", errors=errors or "strict")
        )
        await self._fs.write(
            self.as_posix(),
            payload,
            user=self._user,
            request_timeout=request_timeout,
            gzip=gzip,
            metadata=metadata,
        )
        return len(data)

    async def iterdir(
        self, request_timeout: float | None = None
    ) -> AsyncIterator[AsyncSandboxPath]:
        entries = await self._fs.list(
            self.as_posix(),
            depth=1,
            user=self._user,
            request_timeout=request_timeout,
        )
        for entry in entries:
            yield self._with_path(PurePosixPath(entry.path))

    async def mkdir(
        self,
        mode: int = 0o777,
        parents: bool = False,
        exist_ok: bool = False,
        request_timeout: float | None = None,
    ) -> None:
        del mode
        if (
            not parents
            and self._path.parent != self._path
            and not await self.parent.exists(request_timeout=request_timeout)
        ):
            raise FileNotFoundException(
                f"Parent directory does not exist: {self.parent}"
            )
        created = await self._fs.make_dir(
            self.as_posix(), user=self._user, request_timeout=request_timeout
        )
        if not created and not exist_ok:
            raise FileExistsError(f"Directory already exists: {self}")

    async def touch(
        self,
        mode: int = 0o666,
        exist_ok: bool = True,
        request_timeout: float | None = None,
    ) -> None:
        del mode
        if await self.exists(request_timeout=request_timeout):
            if not exist_ok:
                raise FileExistsError(f"File already exists: {self}")
            return
        await self.write_bytes(b"", request_timeout=request_timeout)

    async def unlink(
        self, missing_ok: bool = False, request_timeout: float | None = None
    ) -> None:
        try:
            info = await self.stat(request_timeout=request_timeout)
        except FileNotFoundException:
            if missing_ok:
                return
            raise
        if info.type == FileType.DIR:
            raise IsADirectoryError(f"Is a directory: {self}")
        await self._fs.remove(
            self.as_posix(), user=self._user, request_timeout=request_timeout
        )

    async def rmdir(self, request_timeout: float | None = None) -> None:
        if await self._fs.list(
            self.as_posix(), depth=1, user=self._user, request_timeout=request_timeout
        ):
            raise OSError(f"Directory not empty: {self}")
        await self._fs.remove(
            self.as_posix(), user=self._user, request_timeout=request_timeout
        )

    async def rename(
        self,
        target: str | PurePosixPath | _BaseSandboxPath[Any],
        request_timeout: float | None = None,
    ) -> AsyncSandboxPath:
        target_str = (
            target.as_posix()
            if isinstance(target, (_BaseSandboxPath, PurePosixPath))
            else target
        )
        await self._fs.rename(
            self.as_posix(),
            target_str,
            user=self._user,
            request_timeout=request_timeout,
        )
        return self._with_path(PurePosixPath(target_str))

    async def replace(
        self,
        target: str | PurePosixPath | _BaseSandboxPath[Any],
        request_timeout: float | None = None,
    ) -> AsyncSandboxPath:
        return await self.rename(target, request_timeout=request_timeout)

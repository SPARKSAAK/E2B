import datetime
from pathlib import PurePosixPath
from typing import Literal, cast
from unittest.mock import MagicMock

import pytest
from packaging.version import Version

from e2b import AsyncSandboxPath, SandboxPath
from e2b.connection_config import ConnectionConfig
from e2b.exceptions import FileNotFoundException
from e2b.sandbox.filesystem.filesystem import EntryInfo, FileType, WriteInfo
from e2b.sandbox_async.filesystem.filesystem import Filesystem as AsyncFilesystem
from e2b.sandbox_sync.filesystem.filesystem import Filesystem as SyncFilesystem


def _entry(
    path: str,
    file_type: FileType,
    symlink_target: str | None = None,
    symlink_target_type: Literal[FileType.FILE, FileType.DIR] | None = None,
) -> EntryInfo:
    return EntryInfo(
        name=path.rsplit("/", 1)[-1] or "/",
        type=file_type,
        path=path,
        size=0,
        mode=0o755,
        permissions="rwxr-xr-x",
        owner="user",
        group="user",
        modified_time=datetime.datetime.now(datetime.UTC),
        symlink_target=symlink_target,
        symlink_target_type=symlink_target_type,
    )


class _FakeSyncFS:
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.dirs: set[str] = {"/", "/home", "/home/user"}
        self.symlinks: dict[str, str] = {}

    def read(self, path: str, format: Literal["text", "bytes"] = "text", **_: object):
        target = self.symlinks.get(path, path)
        if target not in self.files:
            raise FileNotFoundException(path)
        return (
            bytearray(self.files[target])
            if format == "bytes"
            else self.files[target].decode()
        )

    def write(self, path: str, data: str | bytes, **_: object) -> WriteInfo:
        self.make_dir(path.rsplit("/", 1)[0] or "/")
        self.files[path] = data.encode() if isinstance(data, str) else bytes(data)
        return WriteInfo(name=path.rsplit("/", 1)[-1], type=FileType.FILE, path=path)

    def exists(self, path: str, **_: object) -> bool:
        return path in self.files or path in self.dirs or path in self.symlinks

    def get_info(self, path: str, **_: object) -> EntryInfo:
        if path in self.symlinks:
            target = self.symlinks[path]
            t_type = (
                FileType.DIR
                if target in self.dirs
                else FileType.FILE
                if target in self.files
                else None
            )
            return _entry(path, FileType.SYMLINK, target, t_type)
        if path in self.dirs:
            return _entry(path, FileType.DIR)
        if path in self.files:
            return _entry(path, FileType.FILE)
        raise FileNotFoundException(path)

    def list(self, path: str, depth: int | None = 1, **_: object) -> list[EntryInfo]:
        del depth
        prefix = "/" if path == "/" else f"{path}/"
        return [
            self.get_info(p)
            for p in sorted((*self.dirs, *self.files, *self.symlinks))
            if p.startswith(prefix) and "/" not in p[len(prefix) :]
        ]

    def make_dir(self, path: str, **_: object) -> bool:
        if path in self.dirs:
            return False
        cur = ""
        for part in path.strip("/").split("/"):
            cur = f"{cur}/{part}"
            self.dirs.add(cur)
        return True

    def remove(self, path: str, **_: object) -> None:
        if path in self.files:
            del self.files[path]
        elif path in self.symlinks:
            del self.symlinks[path]
        elif path in self.dirs:
            self.dirs.remove(path)
        else:
            raise FileNotFoundException(path)

    def rename(self, old_path: str, new_path: str, **_: object) -> EntryInfo:
        self.files[new_path] = self.files.pop(old_path)
        return self.get_info(new_path)


class _FakeAsyncFS:
    def __init__(self) -> None:
        self._sync = _FakeSyncFS()

    async def read(
        self, path: str, format: Literal["text", "bytes"] = "text", **kw: object
    ):
        return self._sync.read(path, format=format, **kw)

    async def write(self, path: str, data: str | bytes, **kw: object) -> WriteInfo:
        return self._sync.write(path, data, **kw)

    async def exists(self, path: str, **kw: object) -> bool:
        return self._sync.exists(path, **kw)

    async def get_info(self, path: str, **kw: object) -> EntryInfo:
        return self._sync.get_info(path, **kw)

    async def list(
        self, path: str, depth: int | None = 1, **kw: object
    ) -> list[EntryInfo]:
        return self._sync.list(path, depth=depth, **kw)

    async def make_dir(self, path: str, **kw: object) -> bool:
        return self._sync.make_dir(path, **kw)

    async def remove(self, path: str, **kw: object) -> None:
        self._sync.remove(path, **kw)

    async def rename(self, old_path: str, new_path: str, **kw: object) -> EntryInfo:
        return self._sync.rename(old_path, new_path, **kw)


def test_filesystem_path_factories():
    config = ConnectionConfig(api_key="e2b_" + "0" * 40)
    sync_fs = SyncFilesystem("http://localhost", Version("0.6.2"), config, MagicMock())
    assert str(sync_fs.root_path()) == "/"
    assert str(sync_fs.user_path()) == "/home/user"
    assert str(sync_fs.user_path(user="root")) == "/root"
    assert str(sync_fs.user_path(user="alice")) == "/home/alice"
    assert str(sync_fs.path("/tmp/foo")) == "/tmp/foo"

    async_fs = AsyncFilesystem(
        "http://localhost", Version("0.6.2"), config, MagicMock()
    )
    assert isinstance(async_fs.root_path(), AsyncSandboxPath)
    assert str(async_fs.user_path()) == "/home/user"
    assert str(async_fs.user_path(user="root")) == "/root"


def test_pure_path_operations():
    fs = cast(SyncFilesystem, _FakeSyncFS())
    p = SandboxPath("/home/user/project/main.py", fs)
    assert p.name == "main.py"
    assert p.stem == "main"
    assert p.suffix == ".py"
    assert str(p.parent) == "/home/user/project"
    assert str(p.with_name("app.py")) == "/home/user/project/app.py"
    assert str(p.with_suffix(".txt")) == "/home/user/project/main.txt"
    assert str(SandboxPath("/home/user", fs) / "a" / "b.txt") == "/home/user/a/b.txt"
    assert SandboxPath("/a/b", fs) == SandboxPath("/a/b", fs)
    assert SandboxPath("/a/b", fs) != PurePosixPath("/a/b")
    assert PurePosixPath("/a/b") not in {SandboxPath("/a/b", fs)}


def test_sync_sandbox_path():
    fake = _FakeSyncFS()
    user_dir = SandboxPath("/home/user", cast(SyncFilesystem, fake))

    example = user_dir / "example.txt"
    assert not example.exists()
    assert example.write_text("hello sandbox") == 13
    assert example.is_file()
    assert example.read_text() == "hello sandbox"

    bin_file = user_dir / "data.bin"
    bin_file.write_bytes(b"\x00\x01")
    assert bin_file.read_bytes() == b"\x00\x01"

    sub = user_dir / "sub" / "nested"
    sub.mkdir(parents=True, exist_ok=True)
    assert sub.is_dir()
    assert sorted(p.name for p in user_dir.iterdir()) == [
        "data.bin",
        "example.txt",
        "sub",
    ]

    with pytest.raises(IsADirectoryError):
        sub.unlink()
    fake.symlinks["/home/user/dir_link"] = "/home/user/sub/nested"
    dir_link = user_dir / "dir_link"
    assert dir_link.is_symlink()
    assert str(dir_link.readlink()) == "/home/user/sub/nested"
    dir_link.unlink()
    assert not dir_link.exists()

    moved = example.rename(user_dir / "moved.txt")
    assert moved.read_text() == "hello sandbox"
    moved.unlink()
    sub.rmdir()


async def test_async_sandbox_path():
    fake = _FakeAsyncFS()
    user_dir = AsyncSandboxPath("/home/user", cast(AsyncFilesystem, fake))

    example = user_dir / "example.txt"
    await example.write_text("hello async")
    assert await example.is_file()
    assert await example.read_text() == "hello async"

    sub = user_dir / "sub"
    await sub.mkdir(parents=True, exist_ok=True)
    assert [p.name async for p in user_dir.iterdir()] == ["example.txt", "sub"]

    with pytest.raises(IsADirectoryError):
        await sub.unlink()
    await example.unlink()
    await sub.rmdir()

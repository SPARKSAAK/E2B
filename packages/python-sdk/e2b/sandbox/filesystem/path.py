from pathlib import PurePosixPath
from typing import Any, Generic, Self, TypeVar, Union

from e2b.connection_config import Username, default_username

_FS = TypeVar("_FS")


def resolve_user_home(user: Username | None = None) -> str:
    """Return the sandbox home directory for ``user`` (defaults to ``/home/user``)."""
    effective_user = user or default_username
    if effective_user == "root":
        return "/root"
    return f"/home/{effective_user}"


def _coerce_path_part(
    part: Union[str, PurePosixPath, "_BaseSandboxPath[Any]"],
) -> str | PurePosixPath:
    if isinstance(part, _BaseSandboxPath):
        return part._path
    return part


class _BaseSandboxPath(Generic[_FS]):
    """
    Shared pure-POSIX path behavior for :class:`SandboxPath` and
    :class:`AsyncSandboxPath`.
    """

    def __init__(
        self,
        path: Union[str, PurePosixPath, "_BaseSandboxPath[_FS]"],
        filesystem: _FS,
        user: Username | None = None,
    ) -> None:
        self._path: PurePosixPath = (
            path._path if isinstance(path, _BaseSandboxPath) else PurePosixPath(path)
        )
        self._fs: _FS = filesystem
        self._user: Username | None = user

    def _with_path(self, new_path: PurePosixPath) -> Self:
        return type(self)(new_path, self._fs, user=self._user)

    @property
    def name(self) -> str:
        return self._path.name

    @property
    def suffix(self) -> str:
        return self._path.suffix

    @property
    def suffixes(self) -> list[str]:
        return self._path.suffixes

    @property
    def stem(self) -> str:
        return self._path.stem

    @property
    def parts(self) -> tuple[str, ...]:
        return self._path.parts

    @property
    def anchor(self) -> str:
        return self._path.anchor

    @property
    def drive(self) -> str:
        return self._path.drive

    @property
    def root(self) -> str:
        return self._path.root

    @property
    def parent(self) -> Self:
        return self._with_path(self._path.parent)

    @property
    def parents(self) -> tuple[Self, ...]:
        return tuple(self._with_path(p) for p in self._path.parents)

    def as_posix(self) -> str:
        return self._path.as_posix()

    def is_absolute(self) -> bool:
        return self._path.is_absolute()

    def joinpath(
        self, *other: Union[str, PurePosixPath, "_BaseSandboxPath[Any]"]
    ) -> Self:
        coerced = [_coerce_path_part(part) for part in other]
        return self._with_path(self._path.joinpath(*coerced))

    def __truediv__(
        self, other: Union[str, PurePosixPath, "_BaseSandboxPath[Any]"]
    ) -> Self:
        return self.joinpath(other)

    def __rtruediv__(self, other: str | PurePosixPath) -> Self:
        return self._with_path(PurePosixPath(other) / self._path)

    def with_name(self, name: str) -> Self:
        return self._with_path(self._path.with_name(name))

    def with_stem(self, stem: str) -> Self:
        return self._with_path(self._path.with_stem(stem))

    def with_suffix(self, suffix: str) -> Self:
        return self._with_path(self._path.with_suffix(suffix))

    def relative_to(
        self, other: Union[str, PurePosixPath, "_BaseSandboxPath[Any]"]
    ) -> PurePosixPath:
        return self._path.relative_to(_coerce_path_part(other))

    def is_relative_to(
        self, other: Union[str, PurePosixPath, "_BaseSandboxPath[Any]"]
    ) -> bool:
        return self._path.is_relative_to(_coerce_path_part(other))

    def match(self, path_pattern: str) -> bool:
        return self._path.match(path_pattern)

    def __str__(self) -> str:
        return self._path.as_posix()

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self._path.as_posix()!r})"

    def __eq__(self, other: object) -> bool:
        if isinstance(other, _BaseSandboxPath):
            return self._path == other._path and self._fs is other._fs
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self._path, id(self._fs)))

    def __lt__(self, other: object) -> bool:
        if isinstance(other, _BaseSandboxPath):
            return self._path < other._path
        return NotImplemented

    def __le__(self, other: object) -> bool:
        if isinstance(other, _BaseSandboxPath):
            return self._path <= other._path
        return NotImplemented

    def __gt__(self, other: object) -> bool:
        if isinstance(other, _BaseSandboxPath):
            return self._path > other._path
        return NotImplemented

    def __ge__(self, other: object) -> bool:
        if isinstance(other, _BaseSandboxPath):
            return self._path >= other._path
        return NotImplemented

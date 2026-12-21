"""Who may upload or read a file, decided by the feature that owns it.

Apps register a policy per purpose (``learning`` registers "lecture" and
"submission" in its ``AppConfig.ready``). Unknown purposes are denied.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Policy:
    can_upload: Callable  # (user, offering) -> bool
    can_read: Callable  # (user, stored_file) -> bool
    allowed_extensions: frozenset[str] | None = None
    max_mb: int = 50
    needs_offering: bool = True
    # The file is its uploader's own (their photo, their submission) and stays open to them.
    # Any other file is the college's: once the uploader may no longer add one like it, they
    # read it only if the policy lets them, like anyone else.
    owned: bool = False


_POLICIES: dict[str, Policy] = {}


def register(purpose: str, policy: Policy) -> None:
    _POLICIES[purpose] = policy


def policy(purpose: str) -> Policy | None:
    return _POLICIES.get(purpose)


def can_read(user, stored_file) -> bool:
    found = policy(stored_file.purpose)
    if found is None:
        return False
    if stored_file.uploaded_by_id == getattr(user, "pk", None) and (
        found.owned or found.can_upload(user, stored_file.offering)
    ):
        return True
    return bool(found.can_read(user, stored_file))


def can_play(user, video) -> bool:
    """The same rule for a lecture video."""
    if (
        video.uploaded_by_id == getattr(user, "pk", None)
        and video_can_upload
        and video_can_upload(user, video.offering)
    ):
        return True
    return bool(video_can_read and video_can_read(user, video))


# Videos belong to lecture content; the learning app registers these.
video_can_upload: Callable | None = None
video_can_read: Callable | None = None


def register_video(*, can_upload: Callable, can_read: Callable) -> None:
    global video_can_upload, video_can_read
    video_can_upload, video_can_read = can_upload, can_read

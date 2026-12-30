"""把系统错误翻译成普通人能看懂、知道怎么办的话。"""

from __future__ import annotations

import errno

from ..i18n import Text, t

_BY_WINERROR = {
    2: "error.not_found",
    3: "error.not_found",
    5: "error.denied",
    19: "error.read_only",
    21: "error.not_ready",
    23: "error.io",
    32: "error.in_use",
    33: "error.in_use",
    39: "error.full",
    53: "error.network",
    59: "error.network",
    64: "error.network",
    67: "error.network",
    80: "error.exists",
    112: "error.full",
    123: "error.bad_name",
    183: "error.exists",
    206: "error.too_long",
    362: "error.cloud",
    1117: "error.io",
    1167: "error.io",
    1231: "error.network",
}

_BY_ERRNO = {
    errno.ENOENT: "error.not_found",
    errno.EACCES: "error.denied",
    errno.EPERM: "error.denied",
    errno.EEXIST: "error.exists",
    errno.ENOTEMPTY: "error.exists",
    errno.ENAMETOOLONG: "error.too_long",
    errno.ENOSPC: "error.full",
    errno.EROFS: "error.read_only",
    errno.EIO: "error.io",
    errno.EBUSY: "error.in_use",
}


def explain(error: OSError) -> Text:
    winerror = getattr(error, "winerror", None)
    key = _BY_WINERROR.get(winerror) if winerror is not None else _BY_ERRNO.get(error.errno)
    if key:
        return t(key)
    code = winerror if winerror is not None else error.errno
    return t("error.other", code=code, detail=error.strerror)

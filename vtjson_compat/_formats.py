"""vtjson string-format and network-format validators.

The string formats use the same standard-library engines vtjson uses (``re``,
``pathlib``, ``urllib``, ``datetime``, ``ipaddress``); parity requires the same
engine, since a different regular-expression implementation would accept a
different dialect. The network formats (``email``, ``domain_name``, ``magic``)
reuse the same third-party packages vtjson does and are imported lazily as
optional extras.
"""

import datetime as dt
import functools
import ipaddress
import pathlib
import re
import sys
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from ._translate import (
    SchemaError,
    _matching,
    _needs_arguments,
    _nullary,
    _predicate,
    _require,
    _text,
    _this_construct,
)
from ._valgebra_api import CompiledValidator
from ._valgebra_api import pattern as _pattern


@_needs_arguments
def regex(
    regex: str,
    name: str | None = None,
    fullmatch: bool = True,  # noqa: FBT001, FBT002
    flags: int = 0,
) -> CompiledValidator:
    """Match strings against a regular expression (full match by default)."""
    if name is not None:
        _text(name, "regex name")
    del name  # the construct's name, which the decorator gives it, as vtjson does
    try:
        compiled = re.compile(regex, flags)
    except Exception as exc:
        msg = f"{regex!r} is an invalid regular expression: {exc}"
        raise SchemaError(msg) from exc
    match = compiled.fullmatch if fullmatch else compiled.match
    if isinstance(compiled.pattern, str):
        # `re` answers every string, so valgebra calls it with no frame of the
        # layer's between. The partial is what takes the construct's name.
        check = functools.partial(match)
        return _matching(match, _predicate(check, _this_construct(), kind=str))

    def check(obj: object) -> bool:
        # A pattern of bytes raises on every string, which vtjson reads as a
        # failure, so the schema admits nothing and its `complement` everything.
        del obj
        return False

    return _predicate(check, _this_construct())


@_nullary
def regex_pattern() -> CompiledValidator:
    """Match strings that are themselves valid regular expressions."""

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            re.compile(obj)
        except re.error:
            return False
        return True

    return _predicate(check, _this_construct())


_PARSED = sys.version_info >= (3, 12)


@_needs_arguments
def glob(pattern: str, name: str | None = None) -> CompiledValidator:
    """Match strings against a Unix filename pattern (``PurePath.match``)."""
    del name  # the construct's name, which the decorator gives it, as vtjson does
    # Probe the pattern once, so a pattern no path can be matched against is a
    # malformed schema rather than a validator that rejects every value.
    try:
        pathlib.PurePath("a").match(pattern)
    except Exception as exc:
        msg = f"{pattern!r} is not a valid filename pattern: {exc}"
        raise SchemaError(msg) from exc
    # `match` parses a pattern handed to it as text at every value, and 3.11's
    # takes it no other way.
    parsed: Any = pathlib.PurePath(pattern) if _PARSED else pattern

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            return pathlib.PurePath(obj).match(parsed)
        except (ValueError, TypeError):
            return False

    return _matching(check, _predicate(check, _this_construct()))


@_nullary
def url() -> CompiledValidator:
    """Match strings parseable as a URL with a scheme and a network location."""

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            result = urlparse(obj)
        except ValueError:
            # A netloc `urlparse` refuses — an unterminated IPv6 bracket, or a
            # host that fails NFKC normalization — is not a URL.
            return False
        return bool(result.scheme and result.netloc)

    return _predicate(check, _this_construct())


# Named once: written in a check, `int | str` builds a union at every value.
_ADDRESS = (int, str, bytes)

_OCTET = "(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])"


@functools.cache
def _spells_ipv4() -> Callable[[object], bool]:
    """Return whether a text is an address `ipaddress.IPv4Address` reads.

    That is four numbers to 255 in ASCII digits, none with a leading zero.
    """
    return _pattern(rf"({_OCTET}\.){{3}}{_OCTET}").is_valid


@_nullary
def ip_address(version: int | None = None) -> CompiledValidator:
    """Match IP addresses of the given version (4, 6, or any).

    A pattern settles the text of an IPv4 address, which `ipaddress` takes ten times
    as long to read, so any other text is asked whether it is an IPv6 one alone.
    """
    spells_ipv4 = _spells_ipv4()
    beside_ipv4 = ipaddress.IPv6Address
    if version == 4:  # noqa: PLR2004
        method = beside_ipv4 = ipaddress.IPv4Address
    elif version == 6:  # noqa: PLR2004
        method = ipaddress.IPv6Address
    elif version is None:
        method = ipaddress.ip_address
    else:
        msg = "version is not 4 or 6"
        raise SchemaError(msg)

    def check(obj: object) -> bool:
        if type(obj) is str and method is not ipaddress.IPv6Address:
            if spells_ipv4(obj):
                return True
            asked = beside_ipv4
        elif isinstance(obj, _ADDRESS):
            asked = method
        else:
            return False
        try:
            asked(obj)
        except (ValueError, ipaddress.AddressValueError):
            return False
        return True

    return _predicate(check, _this_construct())


@_nullary
def date_time(format: str | None = None) -> CompiledValidator:  # noqa: A002
    """Match an ISO 8601 date-time, or a ``strptime`` ``format`` if given."""

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            if format is not None:
                dt.datetime.strptime(obj, format)  # noqa: DTZ007
            else:
                dt.datetime.fromisoformat(obj)
        except (ValueError, TypeError):
            return False
        return True

    return _predicate(check, _this_construct())


@_nullary
def date() -> CompiledValidator:
    """Match an ISO 8601 date."""

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            dt.date.fromisoformat(obj)
        except (ValueError, TypeError):
            return False
        return True

    return _predicate(check, _this_construct())


@_nullary
def time() -> CompiledValidator:
    """Match an ISO 8601 time."""

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            dt.time.fromisoformat(obj)
        except (ValueError, TypeError):
            return False
        return True

    return _predicate(check, _this_construct())


@_nullary
def email(**kw: object) -> CompiledValidator:
    """Match valid email addresses (via ``email_validator``, like vtjson)."""
    email_validator = _require("email_validator", "formats")
    kw.setdefault("check_deliverability", False)

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        try:
            email_validator.validate_email(obj, **kw)  # ty: ignore[missing-attribute]
        except Exception:  # noqa: BLE001  (any rejection means non-member)
            return False
        return True

    return _predicate(check, _this_construct())


@_nullary
def domain_name(
    ascii_only: bool = True,  # noqa: FBT001, FBT002
    resolve: bool = False,  # noqa: FBT001, FBT002
) -> CompiledValidator:
    """Match valid domain names (via ``idna``, like vtjson).

    With ``ascii_only=False`` IDNA names are allowed; ``resolve=True`` also
    checks that the name resolves (needs ``dnspython``).
    """
    idna = _require("idna", "formats")
    resolver = _require("dns.resolver", "formats") if resolve else None
    ascii_re = re.compile(r"[\x00-\x7F]*")

    def check(obj: object) -> bool:
        if not isinstance(obj, str):
            return False
        if ascii_only and not ascii_re.fullmatch(obj):
            return False
        try:
            idna.encode(obj, uts46=False)  # ty: ignore[missing-attribute]
        except idna.core.IDNAError:  # ty: ignore[missing-attribute]
            return False
        if resolve:
            try:
                resolver.resolve(obj)  # ty: ignore[missing-attribute]
            except Exception:  # noqa: BLE001  (an unresolvable name is a non-member)
                return False
        return True

    return _predicate(check, _this_construct())


_BUFFER = (str, bytes)


@_needs_arguments
def magic(mime_type: str, name: str | None = None) -> CompiledValidator:
    """Match a buffer whose libmagic MIME type equals ``mime_type``.

    Needs the optional ``python-magic`` package (and the system libmagic
    library); install it with ``pip install valgebra-vtjson[magic]``.
    """
    _text(mime_type, "mime type")
    detector = _require("magic", "magic")
    del name  # the construct's name, which the decorator gives it, as vtjson does

    def check(obj: object) -> bool:
        if not isinstance(obj, _BUFFER):
            return False
        try:
            detected = detector.from_buffer(obj, mime=True)  # ty: ignore[missing-attribute]
        except Exception:  # noqa: BLE001  (any detection failure means non-member)
            return False
        return detected == mime_type

    return _predicate(check, _this_construct())

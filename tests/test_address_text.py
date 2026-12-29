"""The text `ip_address` admits is the text `ipaddress` reads, on this interpreter.

A pattern settles the text of an IPv4 address, and `ip_address()` asks any other text
whether it is an IPv6 address alone. So the pattern is held to `ipaddress` over every
spelling of an octet at each of the four places, and each version to vtjson over the
text around an address: other digits, a line's end, a mask, a zone.
"""

from __future__ import annotations

import ipaddress
from typing import Any

import pytest
import vtjson as vt

import vtjson_compat as vg

# Every octet of up to three digits, the leading zeros and the empty one included,
# and those just past them.
OCTETS = [
    "",
    *(str(n) for n in range(1001)),
    *(f"{n:02d}" for n in range(10)),
    *(f"{n:03d}" for n in range(100)),
    "0000",
    "-1",
    "+1",
    " 1",
    "1 ",
    "1_0",
    "0x1",
    "a",
]


class _Text(str):
    """A text of a class of its own, which `ipaddress` asks for the text it reads."""

    __slots__ = ()

    def __str__(self) -> str:
        """Return an address for `worker`, and `worker` for an address."""
        return "1.2.3.4" if self == "worker" else "worker"


VALUES: list[object] = [
    "192.168.10.24",
    "0.0.0.0",  # noqa: S104  (an address as text)
    "255.255.255.255",
    "1.2.3",
    "1.2.3.4.5",
    "1.2.3.4\n",
    "\n1.2.3.4",
    "1.2.3.4 ",
    "1.2.3.4/32",
    "1.2.3.4%eth0",
    "1,2,3,4",
    "1..3.4",
    "\u0661.2.3.4",  # an Arabic-Indic one, a digit `int` reads
    "\uff11.2.3.4",  # a fullwidth one
    "\u00b2.2.3.4",  # a superscript two
    "::",
    "::1",
    "2001:db8::1",
    "::ffff:1.2.3.4",
    "::ffff:01.2.3.4",
    "fe80::1%eth0",
    "fe80::1%",
    "::1/128",
    "1.2.3.4::",
    "",
    "worker",
    _Text("1.2.3.4"),
    _Text("worker"),
    _Text("::1"),
    0,
    1,
    True,
    -1,
    2**32,
    2**128,
    b"\x01\x02\x03\x04",
    b"1.2.3.4",
    bytes(16),
    bytearray(4),
    1.5,
    None,
    ipaddress.IPv4Address(1),
]


def _reads(text: str) -> bool:
    try:
        ipaddress.IPv4Address(text)
    except ValueError:
        return False
    return True


@pytest.mark.parametrize("place", range(4))
@pytest.mark.parametrize("version", [4, None])
def test_each_spelling_of_an_octet_is_read_as_ipaddress_reads_it(
    version: int | None, place: int
) -> None:
    """The pattern admits the texts of `IPv4Address`, and no other."""
    admits = vg.ip_address(version).is_valid
    around = ["1", "2", "3", "4"]
    texts = [".".join([*around[:place], o, *around[place + 1 :]]) for o in OCTETS]
    apart = [text for text in texts if admits(text) != _reads(text)]
    assert not apart
    assert sum(map(admits, texts)) == 256  # one spelling a number


@pytest.mark.parametrize("version", [None, 4, 6])
def test_each_version_reads_a_value_as_vtjson_does(version: Any) -> None:
    """A text no pattern settles, and an address that is no text, are read alike."""
    layer = vg.ip_address(version)

    def told(value: object) -> bool:
        try:
            vt.validate(vt.ip_address(version), value)
        except vt.ValidationError:
            return False
        return True

    apart = [value for value in VALUES if layer.is_valid(value) != told(value)]
    assert not apart


def test_a_refused_address_is_named_by_its_construct() -> None:
    """The pattern is no part of what a refusal says."""
    with pytest.raises(vg.ValidationError) as refused:
        vg.validate(vg.ip_address(), "worker")
    (failure,) = refused.value.errors
    assert failure["code"] == "predicate_failed"
    assert failure["expected"] == "a passing ip_address"

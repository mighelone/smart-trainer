"""Messages of the OpenBikeControl protocol, which BikeControl uses to relay controller buttons.

Spec: https://github.com/OpenBikeControl/openbikecontrol-protocol (PROTOCOL.md, MDNS.md).
Every message starts with a type byte; the same bytes travel over BLE and TCP::

    01 01 01 02 00     button state: (button id, state) pairs; Shift Up pressed, Down released
    02 55 01           device status: battery 85 %, controller connected
    04 01 05 ...       app info, sent by the app: which buttons it handles

Over TCP the messages carry no length, and one read can hold several: BikeControl writes the
press and the release of a tap back to back. :func:`parse` finds where each one ends from what
a message can contain. A message cut in two by a read is not put back together.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from enum import IntEnum

log = logging.getLogger(__name__)

SERVICE_TYPE = "_openbikecontrol._tcp.local."  # mDNS service the device advertises (MDNS.md)

BUTTON_STATE = 0x01  # device → app: (button id, state) pairs
DEVICE_STATUS = 0x02  # device → app, TCP only: battery, connected
APP_INFO = 0x04  # app → device: app id, version, buttons it handles
APP_INFO_VERSION = 0x01  # version of the app info layout
STATUS_LENGTH = 3  # type, battery, connected
NO_BATTERY = 0xFF  # battery byte of a device without one
MAX_TEXT = 32  # longest app id or version, in UTF-8 bytes


class ObcButton(IntEnum):
    """Button ids the app handles (PROTOCOL.md, "Gear shifting" and "Training Controls")."""

    SHIFT_UP = 0x01
    SHIFT_DOWN = 0x02
    PAUSE = 0x33
    CHANGE_MODE = 0x38


@dataclass(frozen=True)
class ButtonState:
    """A button state message: the state of the buttons that changed.

    Attributes:
        states (dict[int, int]): State by button id: ``0`` released, ``1`` pressed, more for
            analog buttons.
    """

    states: dict[int, int]


@dataclass(frozen=True)
class DeviceStatus:
    """A device status message.

    Attributes:
        battery (int | None): Battery level in percent, ``None`` if the device has none.
        connected (bool): Whether the device has a controller connected and is ready.
    """

    battery: int | None
    connected: bool


Message = ButtonState | DeviceStatus


def encode_app_info(app_id: str, version: str, buttons: list[int]) -> bytes:
    """Encode the app info message: who the app is and which buttons it handles.

    Args:
        app_id (str): Lowercase app id, at most :data:`MAX_TEXT` bytes.
        version (str): App version, at most :data:`MAX_TEXT` bytes.
        buttons (list[int]): Button ids the app handles; empty means all of them.

    Returns:
        bytes: The message.
    """
    app = app_id.encode()[:MAX_TEXT]
    ver = version.encode()[:MAX_TEXT]
    return bytes(
        [APP_INFO, APP_INFO_VERSION, len(app), *app, len(ver), *ver, len(buttons), *buttons]
    )


def parse(chunk: bytes) -> list[Message]:
    """Decode the messages in what was received in one read.

    Bytes that don't divide into whole messages are decoded as far as possible; an unknown
    message type ends the decoding, as its length is unknown, and is logged.

    Args:
        chunk (bytes): Bytes from one read of the stream.

    Returns:
        list[Message]: The messages, in order.
    """
    messages: list[Message] = []
    start = 0
    for end in _split(chunk) or _best_effort_split(chunk):
        messages.append(_decode(chunk[start:end]))
        start = end
    if start < len(chunk):
        log.warning("unknown OpenBikeControl message %s", chunk[start:].hex(" "))
    return messages


def _decode(message: bytes) -> Message:
    """Decode one button state or device status message.

    Args:
        message (bytes): The message, with its type byte.

    Returns:
        Message: The decoded message.
    """
    if message[0] == DEVICE_STATUS:
        return DeviceStatus(None if message[1] == NO_BATTERY else message[1], message[2] == 1)
    pairs = message[1:]
    # a trailing odd byte is half a pair: ignored
    return ButtonState(dict(zip(pairs[::2], pairs[1::2], strict=False)))


def _split(chunk: bytes) -> list[int]:
    """Divide a chunk into whole messages, preferring short ones.

    Works backwards, so that a message end is only accepted when the bytes after it divide
    into messages too.

    Args:
        chunk (bytes): Bytes from one read of the stream.

    Returns:
        list[int]: Where each message ends, or an empty list if the chunk doesn't divide.
    """
    ends: dict[int, int] = {}  # message end by message start
    for start in reversed(range(len(chunk))):
        for end in _possible_ends(chunk, start):
            if end == len(chunk) or end in ends:
                ends[start] = end
                break
    split, start = [], 0
    while start in ends:
        start = ends[start]
        split.append(start)
    return split


def _possible_ends(chunk: bytes, start: int) -> Iterator[int]:
    """Where a message could end, from what its type can contain.

    A button state message names each button once, and no button has id 0.

    Args:
        chunk (bytes): Bytes from one read of the stream.
        start (int): Index of the message's type byte.

    Yields:
        int: Index after the message, shortest message first.
    """
    if chunk[start] == DEVICE_STATUS:
        end = start + STATUS_LENGTH
        if end <= len(chunk) and chunk[end - 1] in (0, 1):  # connected: no or yes
            yield end
    elif chunk[start] == BUTTON_STATE:
        seen = {0}
        for index in range(start + 1, len(chunk) - 1, 2):
            if chunk[index] in seen:
                return
            seen.add(chunk[index])
            yield index + 2


def _best_effort_split(chunk: bytes) -> list[int]:
    """Divide a malformed chunk: leading statuses, then a button state up to the end.

    Args:
        chunk (bytes): Bytes from one read of the stream.

    Returns:
        list[int]: Where each message ends; unknown bytes after the last one are left out.
    """
    split, start = [], 0
    while chunk[start : start + 1] == bytes([DEVICE_STATUS]) and start + STATUS_LENGTH <= len(
        chunk
    ):
        start += STATUS_LENGTH
        split.append(start)
    if chunk[start : start + 1] == bytes([BUTTON_STATE]):
        split.append(len(chunk))
    return split


import json
import struct


HEADER_FORMAT = "!II"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

MAX_METADATA_SIZE = 1024 * 1024
MAX_IMAGE_SIZE = 20 * 1024 * 1024


def recv_exact(connection, size):
    data = bytearray()

    while len(data) < size:
        chunk = connection.recv(size - len(data))

        if not chunk:
            raise ConnectionError("Connection closed unexpectedly")

        data.extend(chunk)

    return bytes(data)


def send_message(connection, metadata, image=b""):
    metadata_bytes = json.dumps(
        metadata, allow_nan=False
    ).encode("utf-8")

    metadata_size = len(metadata_bytes)
    image_size = len(image)

    if metadata_size > MAX_METADATA_SIZE:
        raise ValueError("Metadata exceeds maximum size")

    if image_size > MAX_IMAGE_SIZE:
        raise ValueError("Image exceeds maximum size")

    header = struct.pack(
        HEADER_FORMAT,
        metadata_size,
        image_size
    )

    connection.sendall(header)
    connection.sendall(metadata_bytes)

    if image:
        connection.sendall(image)


def receive_message(connection):
    header = recv_exact(connection, HEADER_SIZE)

    metadata_size, image_size = struct.unpack(
        HEADER_FORMAT,
        header
    )

    if not 0 < metadata_size <= MAX_METADATA_SIZE:
        raise ValueError("Invalid metadata size")

    if image_size > MAX_IMAGE_SIZE:
        raise ValueError("Invalid image size")

    metadata_bytes = recv_exact(connection, metadata_size)
    metadata = json.loads(metadata_bytes.decode("utf-8"))

    if not isinstance(metadata, dict):
        raise ValueError("Metadata must be a JSON object")

    image = recv_exact(connection, image_size)

    return metadata, image


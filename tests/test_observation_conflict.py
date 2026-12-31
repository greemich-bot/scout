
import hashlib

from copy import deepcopy
from pathlib import Path
from uuid import uuid4

from src.camera.capture import Camera
from src.sensors.environment import Environment
from src.network.client import Client
from src.network.exceptions import ObservationRejectedError


def expect_rejection(client, metadata, image):
    try:
        client.send(metadata, image)

    except ObservationRejectedError as error:
        assert "different metadata" in str(error)
        print(f"Correctly rejected: {error}")

    else:
        raise AssertionError("Conflicting observation accepted")


def main():
    with Environment() as environment:
        readings = environment.read()

    with Camera() as camera:
        capture = camera.capture()
        second_capture = camera.capture()

    image_path = Path(capture["path"])
    image = image_path.read_bytes()

    second_image = Path(second_capture["path"]).read_bytes()

    assert image != second_image, "Test images must be different"

    metadata = {
        "protocol_version": 1,
        "message_type": "observation",
        "device_id": "scout-001",
        "growing_area_id": "area-001",
        "observation_id": str(uuid4()),
        "sensors": readings,
        "image": {
            "filename": image_path.name,
            "timestamp": capture["timestamp"],
            "format": "jpeg",
            "size_bytes": len(image),
            "capture_ms": round(capture["capture_ms"], 2),
            "sha256": hashlib.sha256(image).hexdigest()
        }
    }

    client = Client()

    print(f"Observation ID: {metadata['observation_id']}")

    print("\n1. Original observation")

    result = client.send(metadata, image)

    assert result["response"]["message"] == "Observation stored"

    print("Original observation stored")

    print("\n2. Identical retransmission")

    result = client.send(metadata, image)

    assert result["response"]["message"] == "Observation already stored"

    print("Identical observation accepted")

    print("\n3. Conflicting sensor readings")

    sensor_conflict = deepcopy(metadata)
    sensor_conflict["sensors"]["temperature_c"] += 1

    expect_rejection(client, sensor_conflict, image)

    print("\n4. Conflicting image")

    image_conflict = deepcopy(metadata)

    image_conflict["image"]["size_bytes"] = len(second_image)
    image_conflict["image"]["sha256"] = hashlib.sha256(
        second_image
    ).hexdigest()

    expect_rejection(client, image_conflict, second_image)

    print("\n5. Retransmit original observation")

    result = client.send(metadata, image)

    assert result["response"]["message"] == "Observation already stored"

    print("Original observation remains intact")

    print("\nAll observation conflict tests passed")


if __name__ == "__main__":
    main()

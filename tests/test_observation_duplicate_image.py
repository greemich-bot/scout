
import json
import hashlib

from pathlib import Path
from uuid import uuid4

from src.camera.capture import Camera
from src.sensors.environment import Environment
from src.network.client import Client


def main():
    with Environment() as environment:
        readings = environment.read()

    with Camera() as camera:
        capture = camera.capture()

    image_path = Path(capture["path"])
    image = image_path.read_bytes()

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
    print(f"Image size: {len(image) / 1024:.2f} KiB")
    print(f"SHA-256: {metadata['image']['sha256']}")

    print("\nFirst transmission:")

    first = client.send(metadata, image)

    print(json.dumps(first, indent=4))

    assert first["response"]["status"] == "ok"
    assert first["response"]["message"] == "Observation stored"

    print("\nDuplicate transmission:")

    second = client.send(metadata, image)

    print(json.dumps(second, indent=4))

    assert second["response"]["status"] == "ok"
    assert second["response"]["message"] == "Observation already stored"

    print("\nDuplicate image observation test passed")


if __name__ == "__main__":
    main()

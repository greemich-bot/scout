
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
    result = client.send(metadata, image)

    print("Sent metadata:")
    print(json.dumps(metadata, indent=4))

    print("\nTransmission result:")
    print(json.dumps(result, indent=4))

    print(f"\nImage size: {len(image) / 1024:.2f} KiB")


if __name__ == "__main__":
    main()

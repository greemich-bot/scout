
import hashlib
import json

from pathlib import Path
from uuid import uuid4

from src.camera.capture import Camera
from src.sensors.environment import Environment
from src.storage.database import Database
from src.storage.observations import ObservationStorage
from src.network.client import Client
from src.network.delivery import DeliveryManager


def main():
    database = Database()
    storage = ObservationStorage(database)
    client = Client()
    delivery = DeliveryManager(database, client)

    # Capture environmental readings
    with Environment() as environment:
        sensors = environment.read()

    # Capture image
    with Camera() as camera:
        capture = camera.capture()

    image_path = Path(capture["path"])
    image = image_path.read_bytes()

    # Construct observation metadata
    metadata = {
        "protocol_version": 1,
        "message_type": "observation",
        "observation_id": str(uuid4()),
        "device_id": "scout-001",
        "growing_area_id": "area-001",
        "sensors": sensors,
        "image": {
            "filename": image_path.name,
            "timestamp": capture["timestamp"],
            "format": "jpeg",
            "size_bytes": len(image),
            "capture_ms": round(capture["capture_ms"], 2),
            "sha256": hashlib.sha256(image).hexdigest()
        }
    }

    # Persist before transmission
    observation_id = storage.save(metadata, image_path)

    print("\nObservation saved locally:")
    print(observation_id)

    before = database.get_observation(observation_id)

    print("\nBefore delivery:")
    print(json.dumps(before, indent=4))

    assert before["status"] == "pending"
    assert before["attempts"] == 0

    # Deliver stored observation
    result = delivery.deliver_observation(observation_id)

    print("\nDelivery result:")
    print(json.dumps(result, indent=4))

    after = database.get_observation(observation_id)

    print("\nAfter delivery:")
    print(json.dumps(after, indent=4))

    # Verify successful delivery
    assert after["status"] == "delivered"
    assert after["attempts"] == 1
    assert after["delivered_at"] is not None
    assert after["last_error"] is None
    assert after["metadata"] == metadata
    assert image_path.is_file()
    assert image_path.read_bytes() == image

    print("\nPending observations:",
          database.count_pending_observations())

    print("\nTest passed")


if __name__ == "__main__":
    main()

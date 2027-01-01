
import argparse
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


def enqueue():
    database = Database()
    storage = ObservationStorage(database)

    with Environment() as environment:
        sensors = environment.read()

    with Camera() as camera:
        capture = camera.capture()

    image_path = Path(capture["path"])
    image = image_path.read_bytes()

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

    observation_id = storage.save(metadata, image_path)

    observation = database.get_observation(observation_id)

    assert observation["status"] == "pending"
    assert observation["attempts"] == 0

    print(json.dumps(observation, indent=4))

    print("\nObservation persisted successfully")
    print("Observation ID:", observation_id)
    print("Pending observations:",
          database.count_pending_observations())


def deliver(observation_id):
    database = Database()
    delivery = DeliveryManager(database, Client())

    observation = database.get_observation(observation_id)

    assert observation is not None
    assert observation["status"] == "pending"
    assert observation["attempts"] == 0

    print("\nRecovered observation:")
    print(json.dumps(observation, indent=4))

    metadata, image = delivery.load_payload(observation)

    print("\nPayload integrity verified")
    print("Image size:", len(image), "bytes")
    print("SHA-256:", hashlib.sha256(image).hexdigest())

    result = delivery.deliver_observation(observation_id)

    print("\nDelivery result:")
    print(json.dumps(result, indent=4))

    current = database.get_observation(observation_id)

    assert current["status"] == "delivered"
    assert current["attempts"] == 1
    assert current["delivered_at"] is not None
    assert current["last_error"] is None
    assert current["metadata"] == metadata

    print("\nFinal observation:")
    print(json.dumps(current, indent=4))

    print("\nPersistence test passed")


def main():
    parser = argparse.ArgumentParser()

    commands = parser.add_subparsers(
        dest="command",
        required=True
    )

    commands.add_parser("enqueue")

    deliver_parser = commands.add_parser("deliver")
    deliver_parser.add_argument("observation_id")

    args = parser.parse_args()

    if args.command == "enqueue":
        enqueue()

    elif args.command == "deliver":
        deliver(args.observation_id)


if __name__ == "__main__":
    main()

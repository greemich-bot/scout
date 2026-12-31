
import json

from uuid import uuid4

from src.network.client import Client
from src.sensors.environment import Environment


def main():
    with Environment() as environment:
        readings = environment.read()

    metadata = {
        "protocol_version": 1,
        "message_type": "observation",
        "device_id": "scout-001",
        "growing_area_id": "area-001",
        "observation_id": str(uuid4()),
        "sensors": readings
    }

    client = Client()

    print("First transmission:")

    first = client.send(metadata)

    print(json.dumps(first, indent=4))

    assert first["response"]["status"] == "ok"
    assert first["response"]["message"] == "Observation stored"

    print("\nDuplicate transmission:")

    second = client.send(metadata)

    print(json.dumps(second, indent=4))

    assert second["response"]["status"] == "ok"
    assert second["response"]["message"] == "Observation already stored"

    print("\nDuplicate observation test passed")


if __name__ == "__main__":
    main()

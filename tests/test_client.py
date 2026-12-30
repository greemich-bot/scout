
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

    result = client.send(metadata)

    print("Sent metadata:")
    print(json.dumps(metadata, indent=4))

    print("\nTransmission result:")
    print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()

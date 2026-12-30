
from src.network.client import Client
from src.network.exceptions import ObservationRejectedError


def main():
    client = Client()

    metadata = {
        "protocol_version": 1,
        "message_type": "observation",
        "device_id": "scout-001"
    }

    try:
        client.send(metadata)

    except ObservationRejectedError as error:
        print(f"Observation rejected: {error}")
        print("Test passed")

    else:
        raise AssertionError("Invalid observation was accepted")


if __name__ == "__main__":
    main()

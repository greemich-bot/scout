
import socket
from time import perf_counter

from src.network.protocol import send_message, receive_message
from src.network.exceptions import (
    ProtocolError,
    ObservationRejectedError
)


class Client:
    def __init__(self, host="chloe.local", port=5000, timeout=10):
        self.host = host
        self.port = port
        self.timeout = timeout

    def send(self, metadata, image=b""):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
            client.settimeout(self.timeout)

            start = perf_counter()
            client.connect((self.host, self.port))
            connection_ms = (perf_counter() - start) * 1000

            start = perf_counter()

            send_message(client, metadata, image)
            response, response_image = receive_message(client)

            transfer_ms = (perf_counter() - start) * 1000

            self.validate_response(
                metadata,
                response,
                response_image
            )

            return {
                "response": response,
                "connection_ms": round(connection_ms, 2),
                "transfer_ms": round(transfer_ms, 2)
            }

    @staticmethod
    def validate_response(metadata, response, image):
        if image:
            raise ProtocolError("Unexpected acknowledgment payload")

        required_fields = {
            "status",
            "message",
            "observation_id"
        }

        if not required_fields.issubset(response):
            raise ProtocolError("Missing acknowledgment fields")

        if not isinstance(response["message"], str):
            raise ProtocolError("Invalid acknowledgment message")

        if response["observation_id"] != metadata.get("observation_id"):
            raise ProtocolError("Observation ID mismatch")

        status = response["status"]

        if status == "error":
            raise ObservationRejectedError(response["message"])

        if status != "ok":
            raise ProtocolError("Unknown acknowledgment status")

        if not metadata.get("observation_id"):
            raise ProtocolError("Missing original observation ID")

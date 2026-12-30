
import unittest

from src.network.client import Client
from src.network.exceptions import (
    ProtocolError,
    ObservationRejectedError
)


class TestAcknowledgment(unittest.TestCase):

    def setUp(self):
        self.metadata = {
            "observation_id": "test-001"
        }

        self.response = {
            "status": "ok",
            "message": "Observation received",
            "observation_id": "test-001"
        }

    def test_valid_response(self):
        Client.validate_response(
            self.metadata, self.response, b""
        )

    def test_mismatched_id(self):
        self.response["observation_id"] = "test-002"

        with self.assertRaises(ProtocolError):
            Client.validate_response(
                self.metadata, self.response, b""
            )

    def test_rejected_observation(self):
        self.response["status"] = "error"

        with self.assertRaises(ObservationRejectedError):
            Client.validate_response(
                self.metadata, self.response, b""
            )

    def test_missing_fields(self):
        del self.response["status"]

        with self.assertRaises(ProtocolError):
            Client.validate_response(
                self.metadata, self.response, b""
            )

    def test_unknown_status(self):
        self.response["status"] = "unknown"

        with self.assertRaises(ProtocolError):
            Client.validate_response(
                self.metadata, self.response, b""
            )

    def test_unexpected_payload(self):
        with self.assertRaises(ProtocolError):
            Client.validate_response(
                self.metadata, self.response, b"unexpected"
            )


if __name__ == "__main__":
    unittest.main()


import unittest
import hashlib
import sqlite3 

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch
from uuid import uuid4

from src.storage.database import Database
from src.storage.observations import ObservationStorage
from src.network.delivery import DeliveryManager
from src.network.exceptions import (
    ProtocolError,
    ObservationRejectedError,
    PayloadError
)
from src.storage.exceptions import ObservationStateError


class TestDeliveryManager(unittest.TestCase):

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.root = Path(self.temp_dir.name)

        self.database = Database(self.root / "test.db")
        self.storage = ObservationStorage(self.database)

        self.client = Mock()

        self.delivery = DeliveryManager(
            self.database,
            self.client
        )

        self.metadata = {
            "protocol_version": 1,
            "message_type": "observation",
            "observation_id": str(uuid4()),
            "device_id": "scout-001",
            "growing_area_id": "area-001",
            "sensors": {
                "temperature_c": 24.5,
                "humidity_pct": 50.0
            }
        }
    """Helper methods"""

    def create_image_observation(self):
        image = b"test image data"
        image_path = self.root / "test.jpg"

        image_path.write_bytes(image)

        self.metadata["image"] = {
            "filename": image_path.name,
            "format": "jpeg",
            "size_bytes": len(image),
            "sha256": hashlib.sha256(image).hexdigest()
        }

        observation_id = self.storage.save(
            self.metadata,
            image_path
        )

        observation = self.database.get_observation(
            observation_id
        )

        return observation, image_path, image

    @staticmethod
    def successful_response(metadata, image):
        return {
            "response": {
                "status": "ok",
                "message": "Observation stored",
                "observation_id": metadata["observation_id"]
            },
            "connection_ms": 10.0,
            "transfer_ms": 5.0
        }

    def enqueue_observations(self, count):
        observation_ids = []

        for _ in range(count):
            metadata = {
                **self.metadata,
                "observation_id": str(uuid4())
            }

            observation_id = self.storage.save(metadata)
            observation_ids.append(observation_id)

        return observation_ids


    def test_load_sensor_only_payload(self):
        observation_id = self.storage.save(self.metadata)

        observation = self.database.get_observation(
            observation_id
        )

        metadata, image = self.delivery.load_payload(
            observation
        )

        self.assertEqual(metadata, self.metadata)
        self.assertEqual(image, b"")

    def test_load_image_payload(self):
        observation, _, original_image = (
            self.create_image_observation()
        )

        metadata, image = self.delivery.load_payload(
            observation
        )

        self.assertEqual(metadata, self.metadata)
        self.assertEqual(image, original_image)

    def test_load_missing_image(self):
        observation, image_path, _ = (
            self.create_image_observation()
        )

        image_path.unlink()

        with self.assertRaises(FileNotFoundError):
            self.delivery.load_payload(observation)

    def test_load_truncated_image(self):
        observation, image_path, image = (
            self.create_image_observation()
        )

        image_path.write_bytes(image[:-1])

        with self.assertRaisesRegex(
            ValueError, "Image size mismatch"
        ):
            self.delivery.load_payload(observation)

    def test_load_corrupted_image(self):
        observation, image_path, image = (
            self.create_image_observation()
        )

        corrupted = bytes([image[0] ^ 1]) + image[1:]

        image_path.write_bytes(corrupted)

        with self.assertRaisesRegex(
            ValueError, "Image hash mismatch"
        ):
            self.delivery.load_payload(observation)


    def test_deliver_sensor_only_observation(self):
        observation_id = self.storage.save(self.metadata)

        self.client.send.return_value = {
            "response": {
                "status": "ok",
                "message": "Observation stored",
                "observation_id": observation_id
            },
            "connection_ms": 10.0,
            "transfer_ms": 5.0
        }

        result = self.delivery.deliver_observation(
            observation_id
        )

        self.client.send.assert_called_once_with(
            self.metadata, b""
        )

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "delivered")
        self.assertEqual(observation["attempts"], 1)
        self.assertIsNotNone(observation["delivered_at"])
        self.assertEqual(result, self.client.send.return_value)

    def test_deliver_image_observation(self):
        observation, image_path, image = (
            self.create_image_observation()
        )

        observation_id = observation["observation_id"]

        self.client.send.return_value = {
            "response": {
                "status": "ok",
                "message": "Observation stored",
                "observation_id": observation_id
            },
            "connection_ms": 10.0,
            "transfer_ms": 50.0
        }

        self.delivery.deliver_observation(observation_id)

        self.client.send.assert_called_once_with(
            self.metadata, image
        )

        current = self.database.get_observation(
            observation_id
        )

        self.assertEqual(current["status"], "delivered")
        self.assertEqual(current["attempts"], 1)
        self.assertTrue(image_path.is_file())
        self.assertEqual(image_path.read_bytes(), image)

    def test_deliver_duplicate_acknowledgment(self):
        observation_id = self.storage.save(self.metadata)

        self.client.send.return_value = {
            "response": {
                "status": "ok",
                "message": "Observation already stored",
                "observation_id": observation_id
            },
            "connection_ms": 10.0,
            "transfer_ms": 5.0
        }

        self.delivery.deliver_observation(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "delivered")
        self.assertEqual(observation["attempts"], 1)
        self.assertEqual(
            self.database.count_pending_observations(), 0
        )
    

    def test_delivery_connection_failure(self):
        observation_id = self.storage.save(self.metadata)

        self.client.send.side_effect = ConnectionRefusedError(
            "Connection refused"
        )

        with self.assertRaises(ConnectionRefusedError):
            self.delivery.deliver_observation(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "pending")
        self.assertEqual(observation["attempts"], 1)
        self.assertEqual(
            observation["last_error"], "Connection refused"
        )
        self.assertIsNone(observation["delivered_at"])

    def test_delivery_timeout(self):
        observation_id = self.storage.save(self.metadata)

        self.client.send.side_effect = TimeoutError(
            "Connection timed out"
        )

        with self.assertRaises(TimeoutError):
            self.delivery.deliver_observation(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "pending")
        self.assertEqual(observation["attempts"], 1)
        self.assertEqual(
            observation["last_error"], "Connection timed out"
        )

    def test_delivery_invalid_acknowledgment(self):
        observation_id = self.storage.save(self.metadata)

        self.client.send.side_effect = ProtocolError(
            "Observation ID mismatch"
        )

        with self.assertRaises(ProtocolError):
            self.delivery.deliver_observation(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "pending")
        self.assertEqual(observation["attempts"], 1)
        self.assertEqual(
            observation["last_error"], "Observation ID mismatch"
        )

    def test_delivery_permanent_rejection(self):
        observation_id = self.storage.save(self.metadata)

        self.client.send.side_effect = ObservationRejectedError(
            "Unsupported protocol version"
        )

        with self.assertRaises(ObservationRejectedError):
            self.delivery.deliver_observation(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "rejected")
        self.assertEqual(observation["attempts"], 1)
        self.assertEqual(
            observation["last_error"],
            "Unsupported protocol version"
        )
        self.assertIsNone(observation["delivered_at"])

        self.assertEqual(
            self.database.count_pending_observations(), 0
        )

    def test_delivery_missing_image(self):
        observation, image_path, _ = (
            self.create_image_observation()
        )

        observation_id = observation["observation_id"]

        image_path.unlink()

        with self.assertRaises(PayloadError):
            self.delivery.deliver_observation(observation_id)

        current = self.database.get_observation(
            observation_id
        )

        self.assertEqual(current["status"], "pending")
        self.assertEqual(current["attempts"], 0)
        self.assertIsNotNone(current["last_error"])

        self.client.send.assert_not_called()

    def test_delivery_corrupted_image(self):
        observation, image_path, image = (
            self.create_image_observation()
        )

        observation_id = observation["observation_id"]

        corrupted = bytes([image[0] ^ 1]) + image[1:]
        image_path.write_bytes(corrupted)

        with self.assertRaisesRegex(PayloadError, "Image hash mismatch"):
            self.delivery.deliver_observation(observation_id)

        current = self.database.get_observation(observation_id)

        self.assertEqual(current["status"], "pending")
        self.assertEqual(current["attempts"], 0)
        self.assertEqual(
            current["last_error"], "Image hash mismatch"
        )

        self.client.send.assert_not_called()

    def test_delivery_missing_observation(self):
        with self.assertRaises(ObservationStateError):
            self.delivery.deliver_observation(str(uuid4()))

        self.client.send.assert_not_called()

    def test_delivery_non_pending_observation(self):
        for status in ("delivered", "rejected"):
            with self.subTest(status=status):
                metadata = {
                    **self.metadata,
                    "observation_id": str(uuid4())
                }

                observation_id = self.storage.save(metadata)

                if status == "delivered":
                    self.database.mark_delivered(observation_id)
                else:
                    self.database.mark_rejected(
                        observation_id, "Invalid metadata"
                    )

                original = self.database.get_observation(
                    observation_id
                )

                with self.assertRaises(ObservationStateError):
                    self.delivery.deliver_observation(
                        observation_id
                    )

                current = self.database.get_observation(
                    observation_id
                )

                self.assertEqual(current, original)

        self.client.send.assert_not_called()
    
    """Test empty queues, successful batch processing, and batch limits."""

    def test_process_empty_queue(self):
        summary = self.delivery.process_pending()

        self.assertEqual(summary["selected"], 0)
        self.assertEqual(summary["processed"], 0)
        self.assertEqual(summary["delivered"], 0)
        self.assertEqual(summary["rejected"], 0)
        self.assertEqual(summary["failed"], 0)
        self.assertFalse(summary["stopped_early"])

        self.client.send.assert_not_called()

    def test_process_successful_batch(self):
        self.enqueue_observations(5)

        expected_ids = [
            observation["observation_id"]
            for observation in
            self.database.get_pending_observations()
        ]

        self.client.send.side_effect = (
            self.successful_response
        )

        summary = self.delivery.process_pending()

        self.assertEqual(summary["selected"], 5)
        self.assertEqual(summary["processed"], 5)
        self.assertEqual(summary["delivered"], 5)
        self.assertEqual(summary["failed"], 0)
        self.assertFalse(summary["stopped_early"])

        transmitted_ids = [
            call.args[0]["observation_id"]
            for call in self.client.send.call_args_list
        ]

        self.assertEqual(transmitted_ids, expected_ids)

        self.assertEqual(
            self.database.count_pending_observations(), 0
        )

    def test_process_batch_limit(self):
        self.enqueue_observations(5)

        self.client.send.side_effect = (
            self.successful_response
        )

        summary = self.delivery.process_pending(limit=2)

        self.assertEqual(summary["selected"], 2)
        self.assertEqual(summary["processed"], 2)
        self.assertEqual(summary["delivered"], 2)
        self.assertEqual(self.client.send.call_count, 2)

        self.assertEqual(
            self.database.count_pending_observations(), 3
        )

    """Test that processing continues after a rejection."""
    def test_process_continues_after_rejection(self):
        
        self.enqueue_observations(3)

        ids = [
            observation["observation_id"]
            for observation in
            self.database.get_pending_observations()
        ]

        def send(metadata, image):
            if metadata["observation_id"] == ids[1]:
                raise ObservationRejectedError(
                    "Invalid metadata"
                )

            return self.successful_response(metadata, image)

        self.client.send.side_effect = send

        summary = self.delivery.process_pending()

        self.assertEqual(summary["processed"], 3)
        self.assertEqual(summary["delivered"], 2)
        self.assertEqual(summary["rejected"], 1)
        self.assertEqual(summary["failed"], 0)
        self.assertFalse(summary["stopped_early"])

        statuses = [
            self.database.get_observation(i)["status"]
            for i in ids
        ]

        self.assertEqual(
            statuses,
            ["delivered", "rejected", "delivered"]
        )

        self.assertEqual(
            self.database.count_pending_observations(), 0
        )

    """Test that processing stops after a network failure."""

    def test_process_stops_after_network_failure(self):
        self.enqueue_observations(5)

        ids = [
            observation["observation_id"]
            for observation in
            self.database.get_pending_observations()
        ]

        def send(metadata, image):
            if metadata["observation_id"] == ids[1]:
                raise ConnectionRefusedError(
                    "Connection refused"
                )

            return self.successful_response(metadata, image)

        self.client.send.side_effect = send

        summary = self.delivery.process_pending()

        self.assertEqual(summary["selected"], 5)
        self.assertEqual(summary["processed"], 2)
        self.assertEqual(summary["delivered"], 1)
        self.assertEqual(summary["failed"], 1)
        self.assertTrue(summary["stopped_early"])
        self.assertEqual(
            summary["stop_reason"], "Connection refused"
        )

        self.assertEqual(self.client.send.call_count, 2)

        observations = [
            self.database.get_observation(i)
            for i in ids
        ]

        self.assertEqual(
            [o["status"] for o in observations],
            ["delivered", "pending", "pending",
             "pending", "pending"]
        )

        self.assertEqual(
            [o["attempts"] for o in observations],
            [1, 1, 0, 0, 0]
        )

    def test_process_stops_after_protocol_error(self):
        self.enqueue_observations(3)

        self.client.send.side_effect = ProtocolError(
            "Observation ID mismatch"
        )

        summary = self.delivery.process_pending()

        self.assertEqual(summary["processed"], 1)
        self.assertEqual(summary["delivered"], 0)
        self.assertEqual(summary["failed"], 1)
        self.assertTrue(summary["stopped_early"])

        self.assertEqual(self.client.send.call_count, 1)

        self.assertEqual(
            self.database.count_pending_observations(), 3
        )
    
    """Test corrupted image handling."""


    
    def test_process_continues_after_corrupted_image(self):
        observation, image_path, image = (
            self.create_image_observation()
        )

        corrupted_id = observation["observation_id"]

        image_path.write_bytes(
            bytes([image[0] ^ 1]) + image[1:]
        )

        self.metadata.pop("image")

        valid_ids = self.enqueue_observations(2)

        self.client.send.side_effect = (
            self.successful_response
        )

        summary = self.delivery.process_pending()

        self.assertEqual(summary["processed"], 3)
        self.assertEqual(summary["delivered"], 2)
        self.assertEqual(summary["failed"], 1)
        self.assertFalse(summary["stopped_early"])

        self.assertEqual(self.client.send.call_count, 2)

        corrupted = self.database.get_observation(
            corrupted_id
        )

        self.assertEqual(corrupted["status"], "pending")
        self.assertEqual(corrupted["attempts"], 0)
        self.assertEqual(
            corrupted["last_error"], "Image hash mismatch"
        )

        for observation_id in valid_ids:
            current = self.database.get_observation(
                observation_id
            )

            self.assertEqual(current["status"], "delivered")

        self.assertEqual(
            self.database.count_pending_observations(), 1
        )


    def test_process_propagates_database_failure(self):
        self.enqueue_observations(3)

        self.client.send.side_effect = (
            self.successful_response
        )

        with patch.object(
            self.database,
            "mark_delivered",
            side_effect=sqlite3.OperationalError(
                "Simulated database failure"
            )
        ):
            with self.assertRaises(sqlite3.OperationalError):
                self.delivery.process_pending()

        self.assertEqual(self.client.send.call_count, 1)

        self.assertEqual(
            self.database.count_pending_observations(), 3
        )



if __name__ == "__main__":
    unittest.main()

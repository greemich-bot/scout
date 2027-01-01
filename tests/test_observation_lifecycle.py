
import unittest

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from src.storage.database import Database
from src.storage.observations import ObservationStorage


class TestObservationLifecycle(unittest.TestCase):

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.database = Database(
            Path(self.temp_dir.name) / "test.db"
        )

        self.storage = ObservationStorage(self.database)

    def create_observation(self):
        metadata = {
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

        return self.storage.save(metadata)

    def test_successful_first_attempt(self):
        observation_id = self.create_observation()

        self.assertEqual(
            self.database.count_pending_observations(), 1
        )

        self.database.record_attempt(observation_id)
        self.database.mark_delivered(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "delivered")
        self.assertEqual(observation["attempts"], 1)
        self.assertIsNone(observation["last_error"])
        self.assertIsNotNone(observation["delivered_at"])

        self.assertEqual(
            self.database.count_pending_observations(), 0
        )

    def test_success_after_failures(self):
        observation_id = self.create_observation()

        for error in (
            "Connection refused",
            "Connection timed out"
        ):
            self.database.record_attempt(observation_id)
            self.database.record_failure(
                observation_id, error
            )

            self.assertEqual(
                self.database.count_pending_observations(), 1
            )

        self.database.record_attempt(observation_id)
        self.database.mark_delivered(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "delivered")
        self.assertEqual(observation["attempts"], 3)
        self.assertIsNone(observation["last_error"])
        self.assertIsNotNone(observation["delivered_at"])

        self.assertEqual(
            self.database.count_pending_observations(), 0
        )

    def test_rejection_after_failure(self):
        observation_id = self.create_observation()

        self.database.record_attempt(observation_id)
        self.database.record_failure(
            observation_id, "Connection refused"
        )

        self.database.record_attempt(observation_id)
        self.database.mark_rejected(
            observation_id, "Unsupported protocol version"
        )

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "rejected")
        self.assertEqual(observation["attempts"], 2)
        self.assertEqual(
            observation["last_error"],
            "Unsupported protocol version"
        )
        self.assertIsNone(observation["delivered_at"])

        self.assertEqual(
            self.database.count_pending_observations(), 0
        )

    def test_repeated_failures_remain_pending(self):
        observation_id = self.create_observation()

        original = self.database.get_observation(
            observation_id
        )

        for _ in range(5):
            self.database.record_attempt(observation_id)
            self.database.record_failure(
                observation_id, "Network unreachable"
            )

        current = self.database.get_observation(
            observation_id
        )

        self.assertEqual(current["status"], "pending")
        self.assertEqual(current["attempts"], 5)
        self.assertEqual(
            current["last_error"], "Network unreachable"
        )
        self.assertIsNone(current["delivered_at"])
        self.assertEqual(
            current["metadata"], original["metadata"]
        )
        self.assertEqual(
            current["created_at"], original["created_at"]
        )

        self.assertEqual(
            self.database.count_pending_observations(), 1
        )


if __name__ == "__main__":
    unittest.main()

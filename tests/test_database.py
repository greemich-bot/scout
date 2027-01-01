
import unittest
import sqlite3
import json

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing
from uuid import uuid4

from src.storage.database import Database
from src.storage.exceptions import ObservationStateError


class TestDatabase(unittest.TestCase):

    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)

        self.database = Database(
            Path(self.temp_dir.name) / "test.db"
        )
    

    def create_observation(
        self,
        created_at,
        status="pending",
        observation_id=None
    ):
        metadata = {
            "observation_id": observation_id or str(uuid4()),
            "sensors": {}
        }

        observation_id = self.database.save_observation(
            metadata
        )

        with closing(
            sqlite3.connect(self.database.path)
        ) as connection:
            with connection:
                connection.execute("""
                    UPDATE observations
                    SET created_at = ?, status = ?
                    WHERE observation_id = ?
                """, (
                    created_at,
                    status,
                    observation_id
                ))

        return observation_id

    def test_save_observation(self):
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

        observation_id = self.database.save_observation(
            metadata
        )

        with closing(
            sqlite3.connect(self.database.path)
        ) as connection:

            connection.row_factory = sqlite3.Row

            row = connection.execute("""
                SELECT *
                FROM observations
                WHERE observation_id = ?
            """, (observation_id,)).fetchone()

        self.assertIsNotNone(row)
        self.assertEqual(
            row["observation_id"],
            metadata["observation_id"]
        )
        self.assertEqual(
            json.loads(row["metadata_json"]),
            metadata
        )
        self.assertEqual(row["status"], "pending")
        self.assertEqual(row["attempts"], 0)
        self.assertIsNotNone(row["created_at"])
        self.assertIsNone(row["image_path"])
        self.assertIsNone(row["last_attempt_at"])
        self.assertIsNone(row["delivered_at"])
        self.assertIsNone(row["last_error"])

    
    def test_get_observation(self):
        metadata = {
            "observation_id": str(uuid4()),
            "sensors": {
                "temperature_c": 24.5
            }
        }

        observation_id = self.database.save_observation(
            metadata
        )

        observation = self.database.get_observation(
            observation_id
        )

        self.assertIsNotNone(observation)
        self.assertEqual(observation["metadata"], metadata)
        self.assertEqual(observation["status"], "pending")

    def test_missing_observation(self):
        observation = self.database.get_observation(
            str(uuid4())
        )

        self.assertIsNone(observation)

    def test_empty_pending_queue(self):
        self.assertEqual(
            self.database.get_pending_observations(),
            []
        )

        self.assertEqual(
            self.database.count_pending_observations(),
            0
        )

    def test_pending_retrieval_does_not_remove(self):
        metadata = {
            "observation_id": str(uuid4()),
            "sensors": {}
        }

        self.database.save_observation(metadata)

        first = self.database.get_pending_observations()
        second = self.database.get_pending_observations()

        self.assertEqual(first, second)
        self.assertEqual(
            self.database.count_pending_observations(),
            1
        )

    def test_invalid_limit(self):
        for limit in (0, -1, 1.5, True, None):
            with self.subTest(limit=limit):
                with self.assertRaises(ValueError):
                    self.database.get_pending_observations(
                        limit=limit
                    )


    def test_pending_fifo_order(self):
        newest = self.create_observation(
            "2027-01-01T11:00:00+00:00"
        )

        oldest = self.create_observation(
            "2027-01-01T09:00:00+00:00"
        )

        middle = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        observations = self.database.get_pending_observations()

        ids = [
            observation["observation_id"]
            for observation in observations
        ]

        self.assertEqual(
            ids,
            [oldest, middle, newest]
        )


    def test_pending_timestamp_tie(self):
        timestamp = "2027-01-01T10:00:00+00:00"

        second = self.create_observation(
            timestamp,
            observation_id="00000000-0000-4000-8000-000000000002"
        )

        first = self.create_observation(
            timestamp,
            observation_id="00000000-0000-4000-8000-000000000001"
        )

        observations = self.database.get_pending_observations()

        ids = [
            observation["observation_id"]
            for observation in observations
        ]

        self.assertEqual(ids, [first, second])


    def test_pending_batch_limit(self):
        first = self.create_observation(
            "2027-01-01T09:00:00+00:00"
        )

        second = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.create_observation(
            "2027-01-01T11:00:00+00:00"
        )

        observations = self.database.get_pending_observations(
            limit=2
        )

        ids = [
            observation["observation_id"]
            for observation in observations
        ]

        self.assertEqual(ids, [first, second])

        self.assertEqual(
            self.database.count_pending_observations(),
            3
        )


    def test_pending_status_filter(self):
        self.create_observation(
            "2027-01-01T08:00:00+00:00",
            status="delivered"
        )

        self.create_observation(
            "2027-01-01T09:00:00+00:00",
            status="rejected"
        )

        pending = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        observations = self.database.get_pending_observations()

        self.assertEqual(len(observations), 1)

        self.assertEqual(
            observations[0]["observation_id"],
            pending
        )


    def test_pending_count_by_status(self):
        timestamp = "2027-01-01T10:00:00+00:00"

        self.create_observation(timestamp)
        self.create_observation(timestamp)

        self.create_observation(
            timestamp,
            status="delivered"
        )

        self.create_observation(
            timestamp,
            status="rejected"
        )

        self.assertEqual(
            self.database.count_pending_observations(),
            2
        )
    

    def test_record_attempt(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["attempts"], 1)
        self.assertIsNotNone(observation["last_attempt_at"])
        self.assertEqual(observation["status"], "pending")

    def test_record_multiple_attempts(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        for _ in range(5):
            self.database.record_attempt(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["attempts"], 5)
        self.assertEqual(observation["status"], "pending")

    def test_record_attempt_missing_observation(self):
        with self.assertRaises(ObservationStateError):
            self.database.record_attempt(str(uuid4()))

    def test_record_attempt_non_pending(self):
        for status in ("delivered", "rejected"):
            with self.subTest(status=status):
                observation_id = self.create_observation(
                    "2027-01-01T10:00:00+00:00",
                    status=status
                )

                original = self.database.get_observation(
                    observation_id
                )

                with self.assertRaises(ObservationStateError):
                    self.database.record_attempt(
                        observation_id
                    )

                current = self.database.get_observation(
                    observation_id
                )

                self.assertEqual(current, original)


    def test_record_failure(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)

        self.database.record_failure(
            observation_id,
            ConnectionRefusedError("Connection refused")
        )

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "pending")
        self.assertEqual(observation["attempts"], 1)
        self.assertEqual(
            observation["last_error"],
            "Connection refused"
        )
        self.assertIsNone(observation["delivered_at"])

    def test_record_multiple_failures(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)
        self.database.record_failure(
            observation_id,
            "Connection refused"
        )

        self.database.record_attempt(observation_id)
        self.database.record_failure(
            observation_id,
            "Connection timed out"
        )

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["attempts"], 2)
        self.assertEqual(observation["status"], "pending")
        self.assertEqual(
            observation["last_error"],
            "Connection timed out"
        )

    def test_record_failure_missing_observation(self):
        with self.assertRaises(ObservationStateError):
            self.database.record_failure(
                str(uuid4()),
                "Connection refused"
            )

    def test_record_failure_non_pending(self):
        for status in ("delivered", "rejected"):
            with self.subTest(status=status):
                observation_id = self.create_observation(
                    "2027-01-01T10:00:00+00:00",
                    status=status
                )

                original = self.database.get_observation(
                    observation_id
                )

                with self.assertRaises(ObservationStateError):
                    self.database.record_failure(
                        observation_id,
                        "Connection refused"
                    )

                current = self.database.get_observation(
                    observation_id
                )

                self.assertEqual(current, original)

    def test_mark_delivered(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)
        self.database.mark_delivered(observation_id)

        observation = self.database.get_observation(
            observation_id
        )

        self.assertEqual(observation["status"], "delivered")
        self.assertEqual(observation["attempts"], 1)
        self.assertIsNotNone(observation["delivered_at"])
        self.assertIsNone(observation["last_error"])

    def test_mark_delivered_after_failure(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)

        self.database.record_failure(
            observation_id,
            "Connection refused"
        )

        self.database.record_attempt(observation_id)

        original = self.database.get_observation(
            observation_id
        )

        self.database.mark_delivered(observation_id)

        current = self.database.get_observation(
            observation_id
        )

        self.assertEqual(current["status"], "delivered")
        self.assertEqual(current["attempts"], 2)
        self.assertIsNone(current["last_error"])
        self.assertIsNotNone(current["delivered_at"])

        self.assertEqual(
            current["metadata"],
            original["metadata"]
        )

        self.assertEqual(
            current["created_at"],
            original["created_at"]
        )

        self.assertEqual(
            current["image_path"],
            original["image_path"]
        )

    def test_delivered_removed_from_pending_queue(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)
        self.database.mark_delivered(observation_id)

        self.assertEqual(
            self.database.get_pending_observations(),
            []
        )

        self.assertEqual(
            self.database.count_pending_observations(),
            0
        )

        self.assertIsNotNone(
            self.database.get_observation(observation_id)
        )

    def test_mark_delivered_missing_observation(self):
        with self.assertRaises(ObservationStateError):
            self.database.mark_delivered(str(uuid4()))

    def test_mark_delivered_non_pending(self):
        for status in ("delivered", "rejected"):
            with self.subTest(status=status):
                observation_id = self.create_observation(
                    "2027-01-01T10:00:00+00:00",
                    status=status
                )

                original = self.database.get_observation(
                    observation_id
                )

                with self.assertRaises(ObservationStateError):
                    self.database.mark_delivered(
                        observation_id
                    )

                current = self.database.get_observation(
                    observation_id
                )

                self.assertEqual(current, original)


    def test_mark_rejected(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)

        self.database.mark_rejected(
            observation_id,
            "Unsupported protocol version"
        )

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

    def test_rejected_removed_from_pending_queue(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        self.database.record_attempt(observation_id)

        self.database.mark_rejected(
            observation_id,
            "Invalid metadata"
        )

        self.assertEqual(
            self.database.get_pending_observations(),
            []
        )

        self.assertEqual(
            self.database.count_pending_observations(),
            0
        )

        self.assertIsNotNone(
            self.database.get_observation(observation_id)
        )

    def test_mark_rejected_preserves_data(self):
        observation_id = self.create_observation(
            "2027-01-01T10:00:00+00:00"
        )

        original = self.database.get_observation(
            observation_id
        )

        self.database.mark_rejected(
            observation_id,
            "Invalid metadata"
        )

        current = self.database.get_observation(
            observation_id
        )

        for field in (
            "metadata",
            "image_path",
            "created_at",
            "attempts",
            "last_attempt_at",
            "delivered_at"
        ):
            with self.subTest(field=field):
                self.assertEqual(
                    current[field],
                    original[field]
                )

    def test_mark_rejected_missing_observation(self):
        with self.assertRaises(ObservationStateError):
            self.database.mark_rejected(
                str(uuid4()),
                "Invalid metadata"
            )

    def test_mark_rejected_non_pending(self):
        for status in ("delivered", "rejected"):
            with self.subTest(status=status):
                observation_id = self.create_observation(
                    "2027-01-01T10:00:00+00:00",
                    status=status
                )

                original = self.database.get_observation(
                    observation_id
                )

                with self.assertRaises(ObservationStateError):
                    self.database.mark_rejected(
                        observation_id,
                        "Invalid metadata"
                    )

                current = self.database.get_observation(
                    observation_id
                )

                self.assertEqual(current, original)



if __name__ == "__main__":
    unittest.main()

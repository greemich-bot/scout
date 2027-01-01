
import sqlite3
import json

from datetime import datetime, timezone
from uuid import UUID
from pathlib import Path
from contextlib import closing

from src.storage.exceptions import ObservationStateError


class Database:

    def __init__(self, path="data/scout.db"):
        self.path = Path(path)
        self.path.parent.mkdir(
            parents=True, exist_ok=True
        )

        self.initialize()

    def initialize(self):
        """ Initialize the database and create necessary tables and indexes """
        with closing(sqlite3.connect(self.path)) as connection:

            connection.execute("PRAGMA journal_mode=WAL")

            with connection:
                connection.execute("""
                    CREATE TABLE IF NOT EXISTS observations (
                        observation_id TEXT PRIMARY KEY NOT NULL,
                        metadata_json TEXT NOT NULL,
                        image_path TEXT,
                        created_at TEXT NOT NULL,

                        status TEXT NOT NULL DEFAULT 'pending'
                            CHECK (status IN (
                                'pending',
                                'delivered',
                                'rejected'
                            )),

                        attempts INTEGER NOT NULL DEFAULT 0
                            CHECK (attempts >= 0),

                        last_attempt_at TEXT,
                        delivered_at TEXT,
                        last_error TEXT
                    )
                """)

                connection.execute("""
                    CREATE INDEX IF NOT EXISTS idx_observations_status
                    ON observations (
                        status,
                        created_at,
                        observation_id
                    )
                """)

    def save_observation(self, metadata, image_path=None):
        """ Save a new observation to the database """
        observation_id = str(UUID(metadata["observation_id"]))
        created_at = datetime.now(timezone.utc).isoformat()

        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                connection.execute("""
                    INSERT INTO observations (
                        observation_id,
                        metadata_json,
                        image_path,
                        created_at
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    observation_id,
                    json.dumps(metadata, allow_nan=False),
                    str(image_path) if image_path else None,
                    created_at
                ))

        return observation_id


    @staticmethod
    def deserialize_observation(row):
        """ Convert a SQLite row into a Python dictionary and decode its JSON metadata """
        if row is None:
            return None

        result = dict(row)
        result["metadata"] = json.loads(
            result.pop("metadata_json")
        )

        return result

    def get_observation(self, observation_id):
        """ Retrieve a single observation by its ID """
        observation_id = str(UUID(observation_id))

        with closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row

            row = connection.execute("""
                SELECT *
                FROM observations
                WHERE observation_id = ?
            """, (observation_id,)).fetchone()

            return self.deserialize_observation(row)

    def get_pending_observations(self, limit=100):
        """ Retrieve a list of pending observations, up to the specified limit so we dont overload scout's smaller RAM """
        if type(limit) is not int or limit <= 0:
            raise ValueError("Limit must be a positive integer")

        with closing(sqlite3.connect(self.path)) as connection:
            connection.row_factory = sqlite3.Row

            rows = connection.execute("""
                SELECT *
                FROM observations
                WHERE status = 'pending'
                ORDER BY created_at ASC, observation_id ASC
                LIMIT ?
            """, (limit,)).fetchall()

            return [
                self.deserialize_observation(row)
                for row in rows
            ]

    def count_pending_observations(self):
        """ Count the number of pending observations """
        with closing(sqlite3.connect(self.path)) as connection:
            return connection.execute("""
                SELECT COUNT(*)
                FROM observations
                WHERE status = 'pending'
            """).fetchone()[0]

    
    def record_attempt(self, observation_id):
        """ Record an attempt to process a pending observation """
        observation_id = str(UUID(observation_id))
        attempted_at = datetime.now(timezone.utc).isoformat()

        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE observations
                    SET attempts = attempts + 1,
                        last_attempt_at = ?
                    WHERE observation_id = ?
                      AND status = 'pending'
                """, (
                    attempted_at,
                    observation_id
                ))

                if cursor.rowcount != 1:
                    raise ObservationStateError(
                        "Observation does not exist or is not pending"
                    )


    def record_failure(self, observation_id, error):
        """ Record a failure for a pending observation """
        observation_id = str(UUID(observation_id))
        error = str(error)

        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE observations
                    SET last_error = ?
                    WHERE observation_id = ?
                      AND status = 'pending'
                """, (
                    error,
                    observation_id
                ))

                if cursor.rowcount != 1:
                    raise ObservationStateError(
                        "Observation does not exist or is not pending"
                    )
    
    def mark_delivered(self, observation_id):
        """ Mark a pending observation as delivered """
        observation_id = str(UUID(observation_id))
        delivered_at = datetime.now(timezone.utc).isoformat()

        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE observations
                    SET status = 'delivered',
                        delivered_at = ?,
                        last_error = NULL
                    WHERE observation_id = ?
                      AND status = 'pending'
                """, (
                    delivered_at,
                    observation_id
                ))

                if cursor.rowcount != 1:
                    raise ObservationStateError(
                        "Observation does not exist or is not pending"
                    )


    def mark_rejected(self, observation_id, error):
        """Chloe deliberately rejected an observation with an error"""
        observation_id = str(UUID(observation_id))
        error = str(error)

        with closing(sqlite3.connect(self.path)) as connection:
            with connection:
                cursor = connection.execute("""
                    UPDATE observations
                    SET status = 'rejected',
                        last_error = ?
                    WHERE observation_id = ?
                      AND status = 'pending'
                """, (
                    error,
                    observation_id
                ))

                if cursor.rowcount != 1:
                    raise ObservationStateError(
                        "Observation does not exist or is not pending"
                    )

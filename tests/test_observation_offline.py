
import json

from src.storage.database import Database
from src.network.client import Client
from src.network.delivery import DeliveryManager


def main():
    database = Database()
    client = Client()
    delivery = DeliveryManager(database, client)

    print("Pending before processing:",
          database.count_pending_observations())

    summary = delivery.process_pending()

    print("\nProcessing summary:")
    print(json.dumps(summary, indent=4))

    print("\nPending after processing:",
          database.count_pending_observations())

    print("\nRemaining pending observations:")

    for observation in database.get_pending_observations():
        print(json.dumps({
            "observation_id": observation["observation_id"],
            "status": observation["status"],
            "attempts": observation["attempts"],
            "last_attempt_at": observation["last_attempt_at"],
            "last_error": observation["last_error"]
        }, indent=4))


if __name__ == "__main__":
    main()

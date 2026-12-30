
import json

from src.sensors.environment import Environment


def main():
    with Environment() as environment:
        result = environment.read()

        print(json.dumps(result, indent=4))


if __name__ == "__main__":
    main()

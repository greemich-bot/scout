
from datetime import datetime, timezone
from time import perf_counter, sleep

from smbus2 import SMBus
from bme280 import BME280
from ltr559 import LTR559


class Environment:
    def __init__(self):
        self.bme_bus = SMBus(1)

        try:
            self.ltr_bus = SMBus(1)
        except Exception:
            self.bme_bus.close()
            raise

        try:
            self.bme280 = BME280(i2c_dev=self.bme_bus)
            self.ltr559 = LTR559(i2c_dev=self.ltr_bus)

            self.bme280.get_temperature()
            self.bme280.get_humidity()
            self.bme280.get_pressure()

            sleep(2)

        except Exception:
            self.bme_bus.close()
            self.ltr_bus.close()
            raise

    def read(self):
        start = perf_counter()

        temperature = self.bme280.get_temperature()
        humidity = self.bme280.get_humidity()
        pressure = self.bme280.get_pressure()
        light = self.ltr559.get_lux()
        proximity = self.ltr559.get_proximity()

        elapsed = (perf_counter() - start) * 1000

        return {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "temperature_c": round(temperature, 2),
            "humidity_pct": round(humidity, 2),
            "pressure_hpa": round(pressure, 2),
            "light_lux": round(light, 2),
            "proximity": proximity,
            "read_ms": round(elapsed, 2)
        }

    def close(self):
        self.bme_bus.close()
        self.ltr_bus.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

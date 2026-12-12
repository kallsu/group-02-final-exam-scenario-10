import sys
from pathlib import Path
import unittest
from unittest.mock import Mock

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "backend-api"),
)

from app.services.shipment_service import ShipmentService


class LatestTemperatureTests(unittest.TestCase):

    def test_returns_repository_temperature_reading(self):
        repository = Mock()
        reading = {"event_id": "s10-trace-01", "numeric_value": 10}
        repository.latest_temperature.return_value = reading

        result = ShipmentService(repository).latest_temperature("SHIP-01")

        self.assertEqual(result["item"], reading)
        repository.latest_temperature.assert_called_once_with("SHIP-01")

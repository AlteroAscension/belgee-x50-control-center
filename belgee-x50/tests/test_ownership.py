from datetime import datetime
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from fuel_store import FuelStore, summarize, validate_record
from mileage import summarize_history
from model import project_states


def record(day, odo, liters, full=False, **extra):
    return {"date": day, "odometer_km": odo, "liters": liters, "full_tank": full, **extra}


class FuelTest(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.path = Path(self.directory.name) / "journal.sqlite3"
        self.store = FuelStore(self.path)

    def tearDown(self):
        self.store.close()
        self.directory.cleanup()

    def test_full_tanks_include_partial_refuels_and_exclude_first_and_open_interval(self):
        self.store.save(record("2026-10-01", 1000, 40, True, cost=2000))
        self.store.save(record("2026-10-02", 1200, 10))
        self.store.save(record("2026-10-03", 1500, 30, True))
        self.store.save(record("2026-10-04", 1600, 15))
        summary = summarize(self.store.list())
        self.assertEqual(8.0, summary["l_per_100km"])
        self.assertEqual(500, summary["distance_km"])
        self.assertEqual(40, summary["intervals"][0]["liters"])
        self.assertEqual(95, summary["liters"])

    def test_weighted_consumption_and_separate_currencies(self):
        self.store.save(record("2026-10-01", 1000, 40, True, cost=2000))
        self.store.save(record("2026-10-02", 1500, 40, True, cost=100, currency="BYN"))
        self.store.save(record("2026-10-03", 1750, 30, True, cost=1500))
        summary = summarize(self.store.list())
        self.assertEqual(9.33, summary["l_per_100km"])
        self.assertEqual({"RUB": 3500, "BYN": 100}, summary["costs"])

    def test_persistence_edit_delete_and_backdated_entries(self):
        latest = self.store.save(record("2026-10-03", 1500, 30, True))
        self.store.save(record("2026-10-01", 1000, 40, True))
        self.store.save(record("2026-10-03", 1500, 35, True), latest["id"])
        self.store.close()
        self.store = FuelStore(self.path)
        self.assertEqual(7, summarize(self.store.list())["l_per_100km"])
        self.assertTrue(self.store.delete(latest["id"]))
        self.assertIsNone(summarize(self.store.list())["l_per_100km"])

    def test_bad_data_and_odometer_order(self):
        self.store.save(record("2026-10-03", 1500, 30, True))
        with self.assertRaises(ValueError):
            self.store.save(record("2026-10-01", 2000, 30))
        for payload in (None, record("bad", 100, 30), record("2026-10-01", -1, 30),
                        record("2026-10-01", 100, float("nan")), record("2026-10-01", 100, 0),
                        record("2026-10-01", 100, 30, full="false")):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                validate_record(payload)


class MileageTest(unittest.TestCase):
    start = datetime.fromisoformat("2026-10-01T00:00:00+03:00")
    end = datetime.fromisoformat("2026-10-03T20:00:00+03:00")

    def history(self, values):
        return summarize_history([{"last_changed": time, "state": value} for time, value in values], self.start, self.end)

    def test_timezone_partial_history_and_unknown_days(self):
        result = self.history([("2026-09-30T21:00:00+00:00", 1000),
                               ("2026-10-01T10:00:00+03:00", 1030),
                               ("2026-10-03T10:00:00+03:00", 1100)])
        self.assertEqual(100, result["distance_km"])
        self.assertEqual(30, result["days"][0]["distance_km"])
        self.assertIsNone(result["days"][1]["distance_km"])
        self.assertTrue(result["days"][2]["estimated"])

    def test_invalid_values_resets_and_single_observation(self):
        result = self.history([("2026-10-01T10:00:00+03:00", 1000),
                               ("2026-10-01T11:00:00+03:00", "unavailable"),
                               ("2026-10-01T12:00:00+03:00", "NaN"),
                               ("2026-10-02T10:00:00+03:00", 10),
                               ("2026-10-02T11:00:00+03:00", 25)])
        self.assertEqual(15, result["distance_km"])
        self.assertEqual(1, result["resets"])
        self.assertIsNone(self.history([])["distance_km"])
        self.assertIsNone(self.history([("2026-10-01T10:00:00+03:00", 1000)])["distance_km"])

    def test_registry_resolves_renamed_sensor_without_state_unique_id(self):
        result = project_states([{"entity_id": "sensor.renamed", "state": "25000", "attributes": {}}],
                                [{"entity_id": "sensor.renamed", "unique_id": "car_vehicle_odometer_km", "platform": "belgee_x50"}])
        self.assertEqual(25000, result["vehicle"]["odometer_km"])
        self.assertEqual("sensor.renamed", result["vehicle"]["odometer_entity_id"])


if __name__ == "__main__":
    unittest.main()

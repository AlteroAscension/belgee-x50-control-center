"""Local refueling journal; consumption is measured between full tanks."""

from datetime import date
import math
from pathlib import Path
import sqlite3
from uuid import uuid4


def validate_record(payload: dict) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("Ожидается запись заправки")
    try:
        day = date.fromisoformat(payload.get("date", "")).isoformat()
    except (TypeError, ValueError):
        raise ValueError("Укажите дату заправки") from None
    result = {"date": day}
    for key, label, minimum, maximum in (
        ("odometer_km", "Одометр", 0, 10_000_000),
        ("liters", "Объём", 0.01, 1000),
        ("cost", "Стоимость", 0, 10_000_000),
    ):
        value = payload.get(key)
        if key == "cost" and value in (None, ""):
            result[key] = None
            continue
        try:
            number = float(value)
        except (TypeError, ValueError):
            raise ValueError(f"{label}: введите число") from None
        if isinstance(value, bool) or not math.isfinite(number) or not minimum <= number <= maximum:
            raise ValueError(f"{label}: значение вне допустимого диапазона")
        result[key] = round(number, 3)
    currency = payload.get("currency", "RUB")
    if currency not in ("RUB", "BYN", "EUR", "USD"):
        raise ValueError("Выберите валюту")
    full = payload.get("full_tank", False)
    if not isinstance(full, bool):
        raise ValueError("Укажите, заправлен ли полный бак")
    note = payload.get("note", "")
    if not isinstance(note, str) or len(note) > 300:
        raise ValueError("Примечание: не более 300 символов")
    result.update(currency=currency, full_tank=full, note=note.strip())
    return result


def summarize(records: list[dict]) -> dict:
    ordered = sorted(records, key=lambda r: (r["date"], r["odometer_km"], r["id"]))
    baseline = None
    liters = 0.0
    intervals = []
    costs = {}
    for record in ordered:
        if record["cost"] is not None:
            costs[record["currency"]] = round(costs.get(record["currency"], 0) + record["cost"], 2)
        if baseline is not None:
            liters += record["liters"]
        if record["full_tank"]:
            if baseline is not None:
                distance = record["odometer_km"] - baseline["odometer_km"]
                if distance > 0:
                    intervals.append({"from": baseline["date"], "to": record["date"],
                                      "distance_km": round(distance, 3), "liters": round(liters, 3),
                                      "l_per_100km": round(liters / distance * 100, 2)})
            baseline, liters = record, 0.0
    distance = sum(r["distance_km"] for r in intervals)
    measured_liters = sum(r["liters"] for r in intervals)
    return {"count": len(records), "liters": round(sum(r["liters"] for r in records), 3),
            "costs": costs, "intervals": intervals,
            "distance_km": round(distance, 3),
            "l_per_100km": round(measured_liters / distance * 100, 2) if distance else None}


class FuelStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS refuelings (
            id TEXT PRIMARY KEY, date TEXT NOT NULL, odometer_km REAL NOT NULL,
            liters REAL NOT NULL, cost REAL, currency TEXT NOT NULL,
            full_tank INTEGER NOT NULL, note TEXT NOT NULL)""")
        self.db.commit()

    def close(self):
        self.db.close()

    def list(self):
        result = [dict(r) for r in self.db.execute("SELECT * FROM refuelings ORDER BY date DESC, odometer_km DESC, id DESC")]
        for r in result:
            r["full_tank"] = bool(r["full_tank"])
        return result

    def save(self, payload: dict, record_id: str | None = None):
        record = validate_record(payload)
        records = self.list()
        if record_id is not None and not any(r["id"] == record_id for r in records):
            raise KeyError(record_id)
        for other in records:
            if other["id"] == record_id:
                continue
            if ((other["date"] < record["date"] and other["odometer_km"] > record["odometer_km"])
                    or (other["date"] > record["date"] and other["odometer_km"] < record["odometer_km"])):
                raise ValueError("Одометр противоречит соседним заправкам. Проверьте дату и пробег")
        record["id"] = record_id or uuid4().hex
        with self.db:
            self.db.execute("""INSERT OR REPLACE INTO refuelings
                (id, date, odometer_km, liters, cost, currency, full_tank, note)
                VALUES (:id, :date, :odometer_km, :liters, :cost, :currency, :full_tank, :note)""", record)
        return record

    def delete(self, record_id):
        with self.db:
            return self.db.execute("DELETE FROM refuelings WHERE id = ?", (record_id,)).rowcount > 0

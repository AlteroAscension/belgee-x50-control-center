"""Odometer deltas from HA history, without inventing data for missing periods."""

from datetime import datetime, timedelta
import math


def summarize_history(rows: list[dict], start: datetime, end: datetime) -> dict:
    days = {}
    day = start.date()
    while day <= end.date():
        days[day.isoformat()] = {"date": day.isoformat(), "distance_km": None}
        day += timedelta(days=1)
    samples = []
    for row in rows:
        try:
            value = float(row["state"])
            timestamp = datetime.fromisoformat(row.get("last_updated") or row["last_changed"])
            if timestamp.tzinfo is None or not math.isfinite(value) or value < 0:
                continue
            if timestamp <= end:
                samples.append((timestamp, value))
        except (KeyError, TypeError, ValueError):
            continue
    samples.sort(key=lambda s: s[0])
    previous = None
    total, resets, gaps = 0.0, 0, 0
    covered_start = None
    measured = False
    for timestamp, value in samples:
        if timestamp < start:
            previous = (timestamp, value)
            continue
        local = timestamp.astimezone(start.tzinfo)
        key = local.date().isoformat()
        if key not in days:
            continue
        if covered_start is None:
            covered_start = start if previous is not None else timestamp
        if previous is not None:
            delta = value - previous[1]
            if delta < 0:
                resets += 1
            else:
                measured = True
                total += delta
                # A change after midnight cannot be reliably split between days.
                if previous[0].astimezone(start.tzinfo).date() != local.date() and delta > 0:
                    gaps += 1
                    days[key]["estimated"] = True
                days[key]["distance_km"] = (days[key]["distance_km"] or 0) + delta
        previous = (timestamp, value)
    return {"distance_km": round(total, 3) if measured else None,
            "days": [{**r, "distance_km": round(r["distance_km"], 3) if r["distance_km"] is not None else None}
                     for r in days.values()],
            "covered_from": covered_start.isoformat() if covered_start is not None else None,
            "resets": resets, "cross_day_changes": gaps}

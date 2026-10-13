# Changelog

## 0.3.0

- Replace the speed-first overview with odometer, period mileage, measured fuel consumption and journal expense totals.
- Add persistent refueling records, editing, deletion and full-to-full consumption including intermediate partial refuels; keep currencies separate.
- Read 7/30/90-day mileage from HA Recorder history in HA's time zone, explicitly marking missing data and uncertain day attribution.
- Resolve native integration entities through HA's entity registry instead of assuming unique IDs appear in state attributes.
- Remove unfinished navigation/simulator menu pages; retain trajectory browsing and component diagnostics.
- Validate calculations, persistence, REST operations and the UI at desktop, tablet and phone widths locally. Real HA Ingress validation remains pending.

## 0.2.1

- Recover retained HA trajectory snapshots after startup and every WebSocket reconnect, subscribing before HTTP backfill.
- Keep completed and newer snapshots when delayed events or backfill arrive out of order; duplicate saves leave files unchanged.
- Continue event delivery with older Integration versions that lack the snapshot-list API.

## 0.1.0

- first runnable Home Assistant Ingress application;
- asynchronous read-only HA state backend;
- responsive overview and component diagnostics;
- live WebSocket updates with reconnect;
- legacy entity fallback for the side-by-side migration period.

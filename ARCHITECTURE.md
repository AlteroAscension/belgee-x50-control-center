# Public architecture

Control Center will provide the full-screen Home Assistant interface and own
long-lived application data that does not belong in entity attributes:

- trips and route revisions;
- maps and navigation diagnostics;
- simulation sessions;
- refueling records;
- user-facing support and maintenance workflows.

```text
Belgee X50 HA Integration
          ↓
Control Center backend
          ↓
Responsive Home Assistant UI
```

The backend owns persistent writes. The browser never connects directly to
Gateway, Relay or Navigation. Home Assistant entities and automation actions
remain available independently of the Control Center page.

The interface is planned for desktop, tablet and phone use. Authentication is
provided through the supported Home Assistant application environment.

Security-sensitive implementation and update details are intentionally
excluded from the public pre-release architecture.

## Implemented preview boundary

Version `0.3.0` adds a local SQLite refueling journal owned by Control Center.
Its same-origin Ingress API supports listing, adding, editing and deleting
records without writing HA entities or contacting the vehicle. Browser input
is validated on the backend. Fuel expenses remain separated by currency and
consumption uses distance-weighted full-to-full intervals.

The mileage adapter reads the selected odometer's Recorder history through the
Supervisor HA API. Entity discovery uses HA's entity registry unique IDs, with
legacy entity-ID fallbacks. Daily mileage is grouped in HA's configured time
zone; missing observations, counter decreases and uncertain day attribution
are explicit. This does not move telemetry, pairing or command ownership.

The `0.1.0` backend uses the Supervisor-provided Home Assistant API token to
read `/api/states`, projects only the compact values needed by the UI and
publishes them over its own Ingress WebSocket. It does not connect directly to
Android components and does not expose commands.

```text
Home Assistant state API
    → async Control Center backend
    → compact /api/state
    → /api/ws
    → responsive read-only UI
```

Persistent route/trip storage and the dedicated
Integration transport remain the next implementation boundary.

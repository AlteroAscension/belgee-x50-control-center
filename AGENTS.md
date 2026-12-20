# Belgee X50 Control Center agent guide

Home Assistant add-on/Ingress application for the responsive Belgee X50
dashboard: trips, MapKit maps, simulator, diagnostics and update orchestration.
It consumes the compact event contract from the native HA Integration; it does
not own secure pairing, vehicle command policy or direct head-unit transport.

Read `README.md`, `ARCHITECTURE.md`, `ROADMAP.md` and `docs/`. Cross-project
contracts live in `../belgee-x50-ha-integration/`; the supported existing stack
is `../home-assistant/` plus `../x50-simulator-addon/`. Treat both stacks as
parallel until a documented migration changes ownership.

Keep Ingress layouts responsive and test the add-on locally using the commands
defined by its repository manifest. Do not put HA credentials, trip data or
device endpoints into frontend bundles, logs or fixtures.

<!-- CODEGRAPH_START -->
## CodeGraph

In repositories indexed by CodeGraph (a `.codegraph/` directory exists at the repo root), reach for it BEFORE grep/find or reading files when you need to understand or locate code:

- **MCP tool** (when available): `codegraph_explore` answers most code questions in one call — the relevant symbols' verbatim source plus the call paths between them, including dynamic-dispatch hops grep can't follow. Name a file or symbol in the query to read its current line-numbered source. If it's listed but deferred, load it by name via tool search.
- **Shell** (always works): `codegraph explore "<symbol names or question>"` prints the same output.

If there is no `.codegraph/` directory, skip CodeGraph entirely — indexing is the user's decision.
<!-- CODEGRAPH_END -->

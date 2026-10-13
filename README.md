# Belgee X50 Control Center

Responsive Home Assistant application for Belgee X50 / Geely Coolray.

Open source under the [MIT License](LICENSE).

Version `0.3.0` is an Ingress preview for reviewing vehicle ownership data. It contains:

- responsive desktop/tablet/phone navigation;
- odometer overview and recorded mileage for 7, 30 or 90 days;
- a persistent refueling journal with editing and deletion;
- full-to-full fuel consumption, including intermediate partial refuels;
- separate fuel expense totals for RUB, BYN, EUR and USD;
- Gateway, Relay, Navigation and HA connection state;
- reconnection through a read-only WebSocket;
- compatibility with new Integration IDs and selected legacy entities;
- retained trajectory snapshots with HTTP recovery after reconnection;
- only implemented sections in the navigation; the legacy simulator remains separate.

Home Assistant devices, entities and automation actions belong to
[Belgee X50 HA Integration](https://github.com/AlteroAscension/belgee-x50-ha-integration).
The current supported simulator remains available in
[x50-simulator-addon](https://github.com/AlteroAscension/x50-simulator-addon).

## Project documents

- [ARCHITECTURE.md](ARCHITECTURE.md) — public product boundaries;
- [ROADMAP.md](ROADMAP.md) — public development milestones.

Detailed storage, security, update and migration designs are reviewed privately
until they become stable public contracts.

## Install the preview

Add this GitHub repository to the Home Assistant app/add-on store as a custom
repository, install **Belgee X50 Control Center** and open its Ingress panel.
The preview requests only `homeassistant_api`; it does not use host networking,
privileged mode or direct Relay/Gateway access.

Local domain tests:

```bash
python -m unittest discover -s belgee-x50/tests -v
python -m compileall -q belgee-x50/app belgee-x50/tests
```

## Safety boundary

Vehicle access is read-only. Refueling records are entered by the user and
stored in `/data/ownership.sqlite3`; they are covered by the add-on's normal
data backup. Records survive add-on restarts and updates. Uninstalling the
add-on can remove its data, so keep a backup before uninstalling.

Mileage uses the existing Home Assistant Recorder history, in HA's configured
time zone. Selecting 90 days does not restore purged history. Missing daily
observations are displayed as missing, not as zero driving. If an odometer
increase spans multiple days, it is attributed to the observation date and
marked as uncertain. Odometer decreases are excluded; a single observation
cannot establish mileage. This is recorded odometer activity, not a complete
trip journal.

Consumption needs two full-tank records and every intermediate partial refuel.
The first tank's liters and an unfinished final interval are excluded. The
overall consumption is weighted by distance, not an average of interval rates.
Expense totals are per currency and include the entire entered journal.

The existing simulator remains the supported simulation and full trip analysis
tool until its migration tests pass.

## Local installation of an unpublished preview

Copy the `belgee-x50` directory into `/addons/belgee-x50-control-center` on HA
(for example, through the Samba share's `addons` directory). Refresh the app
store, then install **Belgee X50 Control Center** from **Local apps/add-ons**.
Keep it separate from the repository-installed version while comparing them;
the two installations have independent data. Start it and open its web UI.
An existing repository installation receives `0.3.0` only after that version
is published to the repository.

# unifi — UniFi Network controller: clients and access points

Read-only access to a local UniFi Network controller (UDM, Cloud Key, UniFi OS
console). It answers two room-walk questions: is this device on the network, and
which access point or switch is it attached to, which tells you roughly where it
is. Contributed from a real install (Roland). It is stdlib-only and holds no
house-specific values.

| | |
|---|---|
| **domain** | `house`. A matched client gives evidence for a `device` entity's `content.network` (name, MAC, IP, AP) during a walk or edit, and goes through the usual review-then-confirm flow. This module never writes to the graph. |
| **event_kinds** | `network_presence`: a proposed network match for a device under review. Not `writes_direct`. A match by name or OUI can be wrong, so a person confirms it. |
| **credentials** | A UniFi OS API key from Settings → Control Plane → Integrations. Pass it as `api_key`, set `UNIFI_API_KEY`, or point `UNIFI_KEY_PATH` at a file that holds it. The controller host comes from `UNIFI_HOST` (default `10.0.0.1`). |
| **requires** | Python stdlib only. The controller must be reachable on the LAN. Self-signed certificates are accepted. |

## Functions

| Call | Notes |
|---|---|
| `UniFi().load_inventory(force_refresh=False)` | Fetches devices and connected clients through the Network Integration API v1 and caches them for 10 minutes (`UNIFI_INVENTORY_CACHE`). |
| `.clients`, `.devices`, `.device_by_id(id)` | Connected clients and UniFi-managed devices (APs, switches, gateways). `uplink_device_id` on a client resolves to its AP or switch. |
| `.find_client(q)` / `.find_clients(q)` | Search connected clients by MAC, IP or a name substring. |
| `.clients_on_device(id)` / `.clients_near(name)` | Clients attached to a given AP or switch. |
| `.known_clients(q="")` | Searches the controller's **full known-clients list** (the legacy `rest/user` endpoint): every client it has seen, online or not, with `name`, `hostname`, `last_ip`, `oui` and `last_seen`. |

## Gotcha: the integration client list can omit a connected device

The Network Integration API v1 `clients` list has been seen to leave out a
wireless client that was connected the whole time. It was missing from two
reads a few minutes apart and present on the third (an EcoWater softener,
connected for 21 hours, 2026-12-19). The UniFi web UI and the legacy endpoints
showed it every time. **Before concluding that a device is not on the network,
call `known_clients(q)`.**

## CLI

```
python3 unifi_probe.py list-aps
python3 unifi_probe.py list-clients [--ap "Family Room"]
python3 unifi_probe.py find <name|mac|ip>
python3 unifi_probe.py dump
```

## Provenance

Used in production for room walks at Roland Canyon since 2026-04. `known_clients`
and the env-var credential overrides were added 2026-12-19.

# Ogero Home Assistant Integration

<!-- ha-marketplace:exclude-start -->
[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/release/oraad/ha-ogero.svg)](https://github.com/oraad/ha-ogero/releases)
<!-- ha-marketplace:exclude-end -->

Custom integration for [Ogero](https://ogero.gov.lb/) (Lebanon Telekom). It polls your My Ogero account and exposes usage and billing data as Home Assistant entities.

Powered by [pyogero](https://github.com/oraad/pyogero).

## Installation

After installing the integration, restart Home Assistant if asked to.

<!-- ha-marketplace:exclude-start -->
### HACS (recommended)

| Parameter | Value |
|-----------|--------|
| Repository | `https://github.com/oraad/ha-ogero` |
| Category | Integration |
| Type | Custom repository |

1. In HACS, open **Integrations → ⋮ → Custom repositories**.
2. Add the repository URL above and select **Integration** as the category.
3. Install **Ogero** and restart Home Assistant.

### Open in Home Assistant

Requires [My Home Assistant](https://my.home-assistant.io/) linked to your instance.

[![Open your Home Assistant instance and open this repository in the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=oraad&repository=ha-ogero&category=integration)

[![Open your Home Assistant instance and start setting up the Ogero integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start?domain=ogero)

### Manual

| Parameter | Value |
|-----------|--------|
| Target path | `config/custom_components/ogero` |
| Source | Copy the `custom_components/ogero` folder from this repository |

Restart Home Assistant after copying files.
<!-- ha-marketplace:exclude-end -->

## Configuration

1. Go to **Settings → Devices & services → Add integration**.
2. Search for **Ogero**.
3. Enter your My Ogero username and password.

One integration card is created per Ogero login. Every phone|internet line returned by My Ogero for that login appears as its own device. New lines show up after a reload when Ogero lists them for the account.

### Configuration parameters

| Parameter | Where | Description |
|-----------|--------|-------------|
| Username | Config flow | My Ogero login username |
| Password | Config flow | My Ogero login password |
| Update interval | Integration options | Poll interval (default 1 hour, minimum 15 minutes) |

### Managing lines and credentials

| Action | How |
|--------|-----|
| Hide a line from Home Assistant | Delete that line’s device under **Settings → Devices & services**. The line stays hidden for this login until you remove and re-add the integration or clear the stored `disabled_accounts` list (advanced). |
| Change password | **Reauthenticate** on the integration card, or **Reconfigure** from the integration menu (the login itself cannot change) |
| Change poll interval | **Configure → Ogero options** |

## Removal

1. Open **Settings → Devices & services → Ogero**.
2. Select the integration and choose **Delete** (removes the login and all line devices).
3. To hide a single line, delete that device from **Settings → Devices & services**. To show that line again later, remove and re-add the Ogero integration, or clear `disabled_accounts` on the config entry (advanced).
<!-- ha-marketplace:exclude-start -->
4. If installed via HACS, uninstall **Ogero** from HACS and restart Home Assistant.
5. For a manual install, delete `config/custom_components/ogero` and restart.
<!-- ha-marketplace:exclude-end -->

## Data updates

This integration uses **cloud polling** (`iot_class: cloud_polling`). Ogero does not push updates to Home Assistant; the integration logs into My Ogero on a schedule and refreshes entity states after each successful poll.

- **Default poll interval:** 1 hour (configurable under **Configure → Ogero options**).
- **Allowed range:** 15 minutes minimum, 24 hours maximum.
- **Per line:** Each phone|internet device has its own coordinator; all sensors on that device update together when its poll completes.
- **Availability:** After at least one successful poll, entities **stay available** and keep showing the **last successful** values if a later poll fails (network or portal errors). Diagnostics still report `last_update_success` and any exception for the latest attempt. If you never get a successful poll for a line, entities stay **unavailable** until one succeeds. Use **Reauthenticate** if your My Ogero password changed.
- **Single session:** My Ogero allows one login per account, so signing in from the website or the app ends the integration's session. The integration signs in again on the next poll without asking you to reauthenticate. Requests for all lines run one at a time so they cannot log each other out.
- **Outages and rejected logins:** Timeouts, maintenance pages, a refused login and a session that keeps being replaced are treated as temporary: entities keep their last values and the next poll tries again (after a short back-off). Reauthentication is requested only when Ogero rejects the login in at least three separate polls in a row, so a short outage no longer starts it. Rejections are logged as warnings with Ogero's message.
- **Recommendation:** Avoid very short intervals. Data is fetched via the same web portal as the My Ogero app ([pyogero](https://github.com/oraad/pyogero)); frequent polling adds load on Ogero’s servers without giving true real-time usage.

## Supported accounts and lines

This integration connects to the **My Ogero** cloud service, not to a specific modem model.

### Supported

- Any My Ogero account you can sign in to at [ogero.gov.lb](https://ogero.gov.lb/).
- Each phone|internet line linked to that account (one Home Assistant device per line).
- Multiple usernames (separate integration cards, one per login).

### Not supported

- Lines that do not appear in My Ogero after you log in.
- Controlling your line from Home Assistant (reboot modem, change plan, pay bills, etc.) — monitoring only.
- A documented public Ogero API (the integration reads the same data as the web portal).

## Entities

Quick reference for entities on each line device.

### Sensors

| Entity | Description |
|--------|-------------|
| Quota | Monthly quota (GB, `data_size`) |
| Speed | Connection speed label |
| Total consumption | Total usage (GB) |
| Extra consumption | Usage above quota (GB) |
| Last update | Last Ogero data refresh |
| Outstanding balance | Total outstanding amount (LBP), with unpaid bill history as attributes |

### Binary sensors

| Entity | ON when |
|--------|---------|
| Unpaid bills | At least one unpaid bill |
| Over quota | Extra consumption is above zero |

## Supported functionality

Detailed reference for each entity on an Ogero line device. There are no buttons, switches, or services — read-only monitoring.

### Sensors

- **Quota**
  - **Description:** Monthly data quota in GB from the Ogero dashboard.
  - **Remarks:** Integer display.

- **Speed**
  - **Description:** Connection speed label as shown on the portal (for example `8 Mbps`).
  - **Remarks:** Diagnostic entity; disabled by default (enable in the entity registry if needed). Text sensor; not a numeric speed test.

- **Total consumption**
  - **Description:** Combined upload and download usage in GB.
  - **Remarks:** `device_class: data_size`, `state_class: measurement` (long-term statistics are recorded). Useful for dashboards and history graphs.

- **Extra consumption**
  - **Description:** Usage above the monthly quota in GB.
  - **Remarks:** When greater than zero, the **Over quota** binary sensor is on.

- **Last update**
  - **Description:** Timestamp of the last successful data refresh from Ogero.
  - **Remarks:** Diagnostic entity; disabled by default (enable in the entity registry if needed). `device_class: timestamp` (uses the standard HA icon).

- **Outstanding balance**
  - **Description:** Total outstanding bill amount in LBP.
  - **Remarks:** `device_class: monetary`. When unpaid bills exist, the `unpaid_bills` attribute lists period, amount, and status per bill.

### Binary sensors

- **Unpaid bills**
  - **Description:** On when at least one bill is unpaid.
  - **Remarks:** `device_class: problem`. Use for notifications and dashboards.

- **Over quota**
  - **Description:** On when extra consumption is above zero.
  - **Remarks:** `device_class: problem`. Reflects quota exceeded on the portal.

## Known limitations

These are intentional design boundaries, not bug reports (use [GitHub Issues](https://github.com/oraad/ha-ogero/issues) for defects).

- **Read-only** — You cannot pay bills, change packages, or manage lines from Home Assistant.
- **Unofficial data source** — [pyogero](https://github.com/oraad/pyogero) scrapes the My Ogero website. If Ogero changes their portal, the integration may need an update.
- **Polling latency** — Entity states reflect the last successful poll, not live bandwidth.
- **Currency and units** — Balance is in LBP as returned by Ogero; usage is in GB.
- **Shared session** — All lines under one username share one API client on the parent config entry.
- **Home Assistant version** — Developed and tested against Home Assistant **2026.3.x** (see [requirements.txt](requirements.txt)).

## Use cases

Why add Ogero to Home Assistant?

- **Billing alerts** — Notify when **Unpaid bills** turns on or when outstanding balance crosses a threshold you care about.
- **Quota awareness** — Build dashboard cards for consumption versus quota, or alert when **Over quota** is on before extra charges accumulate.
- **Multi-line homes** — One login with separate devices per internet|phone line, each with its own entities and automations.
- **History and trends** — Record usage sensors with the Recorder to compare months or spot unusual spikes.
- **Wall tablets and voice** — Surface “data used this month” or “any unpaid bills?” on a dashboard or voice assistant.

## Troubleshooting

### Invalid authentication during setup

#### Symptom

The config flow shows **Invalid username or password** (`invalid_auth`).

#### Description

Home Assistant could not log in to My Ogero with the credentials you entered.

#### Resolution

1. Confirm username and password at [ogero.gov.lb](https://ogero.gov.lb/).
2. If you changed your password, open the integration card and use **Reauthenticate**.

### Cannot connect

#### Symptom

The config flow shows **Unable to connect to Ogero** (`cannot_connect`).

#### Description

The integration could not reach the Ogero portal (network or site issue).

#### Resolution

1. Open the My Ogero site in a browser on the same network as Home Assistant.
2. Check firewall or DNS if the site works elsewhere but not on the HA host.
3. Retry setup after Ogero maintenance or outages.

### Entities are unavailable

#### Symptom

Ogero sensors show **unavailable** for one or all lines.

#### Description

No successful poll has produced data yet for that line (first setup, wrong credentials, or persistent errors), or the integration entry was reloaded before any success.

#### Resolution

1. Check **Settings → System → Logs** for `custom_components.ogero` errors.
2. Use **Reauthenticate** on the integration if credentials expired.
3. Avoid very short poll intervals; try the default 1 hour if you suspect rate limiting.

If entities **do** show values but you expect fresher data, open **Download diagnostics** on the integration card: when `last_update_success` is false, the last poll failed but the UI is intentionally showing the previous snapshot until the next successful update.

### Account already configured

#### Symptom

Adding a line fails with **This account is already configured for this login**.

#### Description

That phone|internet line is already set up on this integration card.

#### Resolution

Remove the existing device for that line, or pick a different line in the flow.

### Login already configured

#### Symptom

Setup aborts with **This login is already configured** (`already_configured`).

#### Description

An integration entry already exists for this My Ogero username.

#### Resolution

Use the existing Ogero card, or delete the old entry before adding it again.

### New line in My Ogero but no new device

#### Symptom

A line appears in My Ogero but not in Home Assistant.

#### Description

Devices are created from the account list returned at setup/reload. A short delay or a failed poll can leave the UI out of date.

#### Resolution

1. Reload the integration (**Configure → Reload** on the integration card, or restart Home Assistant).
2. If the line was previously deleted in Home Assistant, remove and re-add the integration (or clear `disabled_accounts` on the config entry) so that serial is no longer excluded.

### Data feels stale

#### Symptom

Values do not change as often as you expect.

#### Description

Polling only runs on the configured interval (default 1 hour).

#### Resolution

Lower **Update interval** in **Configure → Ogero options** (minimum 15 minutes). Remember that shorter intervals increase load on the Ogero portal.

## Examples

Import automations from the blueprint files in this repository:

1. Copy the `blueprints` folder into your Home Assistant `config` directory (for example `config/blueprints/automation/ogero/`), or clone the repo and point Home Assistant at the blueprint path.
2. Go to **Settings → Automations & scenes → Create automation → Create new automation → Use blueprint**.
3. Select the blueprint and fill in the Ogero entities for your line device.

| Blueprint | Purpose | Import |
|-----------|---------|--------|
| [Notify on unpaid bills](blueprints/automation/ogero/notify_unpaid_bills.yaml) | Notification when **Unpaid bills** turns on | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import?blueprint_url=https%3A%2F%2Fgithub.com%2Foraad%2Fha-ogero%2Fraw%2Fmain%2Fblueprints%2Fautomation%2Fogero%2Fnotify_unpaid_bills.yaml) |
| [Notify when over quota](blueprints/automation/ogero/notify_over_quota.yaml) | Notification when **Over quota** turns on | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import?blueprint_url=https%3A%2F%2Fgithub.com%2Foraad%2Fha-ogero%2Fraw%2Fmain%2Fblueprints%2Fautomation%2Fogero%2Fnotify_over_quota.yaml) |
| [Daily usage summary](blueprints/automation/ogero/daily_usage_summary.yaml) | Scheduled notification with consumption and balance | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import?blueprint_url=https%3A%2F%2Fgithub.com%2Foraad%2Fha-ogero%2Fraw%2Fmain%2Fblueprints%2Fautomation%2Fogero%2Fdaily_usage_summary.yaml) |

The Ogero integration must be installed first. After import, pick entities for your line device. Each blueprint uses entity selectors filtered to the `ogero` integration.

## Development

Use the VS Code dev container, then:

```bash
scripts/setup
scripts/develop
```

Home Assistant runs at http://localhost:8123 with debug logging for this integration.

When adding or renaming entities, update the **Supported functionality** section and any related blueprints in the same change.

## License

MIT — see [LICENSE](LICENSE).

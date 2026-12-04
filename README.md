# Ogero Home Assistant Integration

<!-- ha-marketplace:exclude-start -->
[![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=oraad&repository=ha-ogero&category=integration)
[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ogero)
[![GitHub Release](https://img.shields.io/github/release/oraad/ha-ogero.svg)](https://github.com/oraad/ha-ogero/releases)
<!-- ha-marketplace:exclude-end -->

The Ogero integration connects Home Assistant to [Ogero](https://ogero.gov.lb/) (Lebanon Telekom). It polls your My Ogero account and exposes usage and billing data of your phone|internet lines as entities. For example, you can get a notification when a bill is unpaid or when you go over your monthly quota.

Powered by [pyogero](https://github.com/oraad/pyogero).

<!-- ha-marketplace:exclude-start -->
## Installation

Home Assistant 2026.11 and newer install custom integrations through the Marketplace. Older versions use HACS.

1. Open the repository in your instance with the badge above, or go to **Settings → Marketplace**. If **Ogero** is not listed, add the repository `oraad/ha-ogero` with category **Integration**. Install **Ogero** and restart Home Assistant if asked.
2. On Home Assistant older than 2026.11, do the same in HACS: **⋮ → Custom repositories**, repository `https://github.com/oraad/ha-ogero`, type **Integration**, then install **Ogero** and restart.
3. Manual install: download the latest release zip from the [releases page](https://github.com/oraad/ha-ogero/releases), extract it into `config/custom_components/ogero/` and restart Home Assistant.
4. Set up the integration, see [Configuration](#configuration).

Marketplace-only link (Home Assistant 2026.11+): [![Open your Home Assistant instance and open a repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=oraad&repository=ha-ogero&category=integration)
<!-- ha-marketplace:exclude-end -->

## Supported devices

This integration connects to the **My Ogero** cloud service, not to a specific modem model.

- Any My Ogero account you can sign in to at [ogero.gov.lb](https://ogero.gov.lb/).
- Each phone|internet line linked to that account (one Home Assistant device per line).
- Multiple usernames (separate integration cards, one per login).

## Unsupported devices

- Lines that do not appear in My Ogero after you log in.
- Controlling your line from Home Assistant (reboot modem, change plan, pay bills, etc.). The integration is monitoring only.
- A documented public Ogero API. The integration reads the same data as the web portal.

## Prerequisites

1. Have a My Ogero account. You can check it by signing in at [ogero.gov.lb](https://ogero.gov.lb/).
2. Note the username and password of that account.

## Configuration

Add the integration through the UI:

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ogero)

Or go to **Settings → Devices & services → Add integration**, search for **Ogero** and follow the steps.

| Field | Description |
|-------|-------------|
| Username | My Ogero login username |
| Password | My Ogero login password |

One integration card is created per Ogero login. Every phone|internet line returned by My Ogero for that login appears as its own device. New lines show up after a reload when Ogero lists them for the account.

To change the password, use **Reauthenticate** on the integration card, or **Reconfigure** from the integration menu. The login (username) itself cannot change: credentials of a different My Ogero login are rejected ("The credentials belong to a different My Ogero login"). Remove the entry and add the other login instead.

## Configuration options

Open **Configure** on the integration card (**Ogero options**).

| Option | Description |
|--------|-------------|
| Update interval | Poll interval. Default 1 hour, minimum 15 minutes, maximum 24 hours. |

To hide a single line from Home Assistant, delete that line's device under **Settings → Devices & services**. The line stays hidden for this login until you remove and re-add the integration or clear the stored `disabled_accounts` list on the config entry (advanced).

## Supported functionality

Every line device has the entities below. There are no buttons, switches or controls.

### Sensors

- **Quota**
  - **Description:** Monthly data quota in GB from the Ogero dashboard.
  - **Available for:** Every line.
  - **Remarks:** `device_class: data_size`, integer display.

- **Quota usage**
  - **Description:** Share of the monthly quota used, in percent.
  - **Available for:** Every line.
  - **Remarks:** `state_class: measurement`, one decimal.

- **Speed**
  - **Description:** Connection speed label as shown on the portal (for example `8 Mbps`).
  - **Available for:** Every line.
  - **Remarks:** Diagnostic entity; disabled by default (enable it in the entity registry if needed). Text sensor, not a numeric speed test.

- **Total consumption**
  - **Description:** Combined upload and download usage in GB.
  - **Available for:** Every line.
  - **Remarks:** `device_class: data_size`, `state_class: measurement` (long-term statistics are recorded). Useful for dashboards and history graphs.

- **Extra consumption**
  - **Description:** Usage above the monthly quota in GB.
  - **Available for:** Every line.
  - **Remarks:** `device_class: data_size`, `state_class: measurement`. When greater than zero, the **Over quota** binary sensor is on.

- **Last update**
  - **Description:** Timestamp of the last successful data refresh from Ogero.
  - **Available for:** Every line.
  - **Remarks:** Diagnostic entity; disabled by default (enable it in the entity registry if needed). `device_class: timestamp`.

- **Outstanding balance**
  - **Description:** Total outstanding bill amount in LBP.
  - **Available for:** Every line.
  - **Remarks:** `device_class: monetary`. When unpaid bills exist, the `unpaid_bills` attribute lists period, amount and status per bill.

### Binary sensors

- **Unpaid bills**
  - **Description:** On when at least one bill is unpaid.
  - **Available for:** Every line.
  - **Remarks:** `device_class: problem`. Use for notifications and dashboards.

- **Over quota**
  - **Description:** On when extra consumption is above zero.
  - **Available for:** Every line.
  - **Remarks:** `device_class: problem`. Reflects quota exceeded on the portal.

## Examples

Ready-made automations are available as blueprints in this repository.

1. Copy the `blueprints` folder into your Home Assistant `config` directory (for example `config/blueprints/automation/ogero/`), or clone the repo and point Home Assistant at the blueprint path.
2. Go to **Settings → Automations & scenes → Create automation → Create new automation → Use blueprint**.
3. Select the blueprint and fill in the Ogero entities for your line device.

| Blueprint | Purpose | Import |
|-----------|---------|--------|
| [Notify on unpaid bills](https://github.com/oraad/ha-ogero/blob/main/blueprints/automation/ogero/notify_unpaid_bills.yaml) | Notification when **Unpaid bills** turns on | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import?blueprint_url=https%3A%2F%2Fgithub.com%2Foraad%2Fha-ogero%2Fraw%2Fmain%2Fblueprints%2Fautomation%2Fogero%2Fnotify_unpaid_bills.yaml) |
| [Notify when over quota](https://github.com/oraad/ha-ogero/blob/main/blueprints/automation/ogero/notify_over_quota.yaml) | Notification when **Over quota** turns on | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import?blueprint_url=https%3A%2F%2Fgithub.com%2Foraad%2Fha-ogero%2Fraw%2Fmain%2Fblueprints%2Fautomation%2Fogero%2Fnotify_over_quota.yaml) |
| [Daily usage summary](https://github.com/oraad/ha-ogero/blob/main/blueprints/automation/ogero/daily_usage_summary.yaml) | Scheduled notification with consumption and balance | [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import?blueprint_url=https%3A%2F%2Fgithub.com%2Foraad%2Fha-ogero%2Fraw%2Fmain%2Fblueprints%2Fautomation%2Fogero%2Fdaily_usage_summary.yaml) |

The Ogero integration must be installed first. After import, pick entities for your line device. Each blueprint uses entity selectors filtered to the `ogero` integration.

## Data updates
This integration uses **cloud polling** (`iot_class: cloud_polling`). Ogero does not push updates to Home Assistant; the integration logs into My Ogero on a schedule and refreshes entity states after each successful poll.

- **Default poll interval:** 1 hour (configurable under **Configure → Ogero options**).
- **Allowed range:** 15 minutes minimum, 24 hours maximum.
- **Per line:** Each phone|internet device has its own coordinator; all sensors on that device update together when its poll completes.
- **Availability:** After at least one successful poll, entities **stay available** and keep showing the **last successful** values if a later poll fails (network or portal errors). Diagnostics still report `last_update_success` and any exception for the latest attempt. If you never get a successful poll for a line, entities stay **unavailable** until one succeeds. Use **Reauthenticate** if your My Ogero password changed.
- **Single session:** My Ogero allows one login per account, so signing in from the website or the app ends the integration's session. The integration signs in again on the next poll without asking you to reauthenticate. Requests for all lines run one at a time so they cannot log each other out.
- **Outages and rejected logins:** Timeouts, maintenance pages, a refused login and a session that keeps being replaced are treated as temporary: entities keep their last values and the next poll tries again (after a short back-off). Reauthentication is requested only when Ogero rejects the login in at least three separate polls in a row, so a short outage no longer starts it. Rejections are logged as warnings with Ogero's message.
- **Recommendation:** Avoid very short intervals. Data is fetched via the same web portal as the My Ogero app ([pyogero](https://github.com/oraad/pyogero)); frequent polling adds load on Ogero’s servers without giving true real-time usage.

## Known limitations

These are intentional design boundaries, not bug reports (use [GitHub Issues](https://github.com/oraad/ha-ogero/issues) for defects).

- **Read-only** — You cannot pay bills, change packages, or manage lines from Home Assistant.
- **Unofficial data source** — [pyogero](https://github.com/oraad/pyogero) scrapes the My Ogero website. If Ogero changes their portal, the integration may need an update.
- **Polling latency** — Entity states reflect the last successful poll, not live bandwidth.
- **Currency and units** — Balance is in LBP as returned by Ogero; usage is in GB.
- **Shared session** — All lines under one username share one API client on the parent config entry.
- **Home Assistant version** — Requires Home Assistant **2026.3.2** or newer (`hacs.json`).

## Troubleshooting

<details>
<summary>Invalid username or password</summary>

**Symptom**

The config flow shows **Invalid username or password** (`invalid_auth`).

**Description**

Home Assistant could not log in to My Ogero with the credentials you entered.

**Resolution**

1. Confirm username and password at [ogero.gov.lb](https://ogero.gov.lb/).
2. If you changed your password, open the integration card and use **Reauthenticate**.

</details>

<details>
<summary>Unable to connect to Ogero</summary>

**Symptom**

The config flow shows **Unable to connect to Ogero** (`cannot_connect`).

**Description**

The integration could not reach the Ogero portal (network or site issue).

**Resolution**

1. Open the My Ogero site in a browser on the same network as Home Assistant.
2. Check firewall or DNS if the site works elsewhere but not on the HA host.
3. Retry setup after Ogero maintenance or outages.

</details>

<details>
<summary>Entities are unavailable</summary>

**Symptom**

Ogero sensors show **unavailable** for one or all lines.

**Description**

No successful poll has produced data yet for that line (first setup, wrong credentials, or persistent errors), or the integration entry was reloaded before any success.

**Resolution**

1. Check **Settings → System → Logs** for `custom_components.ogero` errors.
2. Use **Reauthenticate** on the integration if credentials expired.
3. Avoid very short poll intervals; try the default 1 hour if you suspect rate limiting.

If entities **do** show values but you expect fresher data, open **Download diagnostics** on the integration card: when `last_update_success` is false, the last poll failed but the UI is intentionally showing the previous snapshot until the next successful update.

</details>

<details>
<summary>This login is already configured</summary>

**Symptom**

Setup aborts with **This login is already configured** (`already_configured`).

**Description**

An integration entry already exists for this My Ogero username.

**Resolution**

Use the existing Ogero card, or delete the old entry before adding it again.

</details>

<details>
<summary>New line in My Ogero but no new device</summary>

**Symptom**

A line appears in My Ogero but not in Home Assistant.

**Description**

Devices are created from the account list returned at setup/reload. A short delay or a failed poll can leave the UI out of date.

**Resolution**

1. Reload the integration (**Configure → Reload** on the integration card, or restart Home Assistant).
2. If the line was previously deleted in Home Assistant, remove and re-add the integration (or clear `disabled_accounts` on the config entry) so that serial is no longer excluded.

</details>

<details>
<summary>Data feels stale</summary>

**Symptom**

Values do not change as often as you expect.

**Description**

Polling only runs on the configured interval (default 1 hour).

**Resolution**

Lower **Update interval** in **Configure → Ogero options** (minimum 15 minutes). Remember that shorter intervals increase load on the Ogero portal.

</details>

<details>
<summary>The integration asks me to reauthenticate</summary>

**Symptom**

A **Reauthenticate** repair prompt appears on the Ogero integration card.

**Description**

Ogero rejected the login in at least three separate polls in a row. A single rejection, an outage, a maintenance page, or signing in from the My Ogero website or app (My Ogero allows one session per account) does not start reauthentication; the integration signs in again on the next poll.

**Resolution**

1. Confirm your username and password at [ogero.gov.lb](https://ogero.gov.lb/).
2. Use **Reauthenticate** (or **Reconfigure**) on the integration card and enter the current password.
3. Check **Settings → System → Logs** for `custom_components.ogero` warnings, which contain Ogero's message.
4. If it keeps coming back, download the integration's **diagnostics** (three dots on the card). The `connection` section shows how many rejected logins were counted, when the next attempt is allowed, and the last code and message Ogero returned (for example code `2002`, "Wrong username/password combination"); it contains no credentials. Include it when you report an issue.

</details>

## Removing the integration

1. Open **Settings → Devices & services → Ogero**.
2. Select the three dots next to the entry and choose **Delete** (removes the login and all line devices).
3. To hide a single line instead, delete that device. To show it again later, remove and re-add the integration, or clear `disabled_accounts` on the config entry (advanced).

<!-- ha-marketplace:exclude-start -->
To also remove the files: uninstall **Ogero** in the Marketplace (or HACS on older Home Assistant) and restart Home Assistant. For a manual install, delete `config/custom_components/ogero` and restart.

## For contributors

### Development

Use the VS Code dev container, then:

```bash
scripts/setup
scripts/develop
```

Home Assistant runs at http://localhost:8123 with debug logging for this integration.

When adding or renaming entities, update the **Supported functionality** section and any related blueprints in the same change.

### License

MIT — see [LICENSE](LICENSE).
<!-- ha-marketplace:exclude-end -->

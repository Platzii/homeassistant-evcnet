# EVC-net (Last Mile Solutions) Charging Station Integration for Home Assistant

This custom integration allows you to monitor and control your EVC-net (Last Mile Solutions) charging station through Home Assistant.

## Disclaimer

**Important Notice**: This integration was developed with the assistance of AI tools, as I have little to no prior experience with Python or Home Assistant integration development. While the code has been tested and appears to function correctly, please use it at your own discretion and report any issues you encounter.

**Testing Environment**: This integration has been primarily tested on the 50five (BELUX) endpoint (`50five-sbelux.evc-net.com`) in combination with a Shell Recharge/NewMotion-Enovates EV charger (Home Advanced 3.0). Compatibility with other EVC-net endpoints or charging station models may vary. Users have confirmed that the 50five Germany (`50five-sde.evc-net.com`), 50five UK (`50five-suk.evc-net.com`), 50five (`50five.evc-net.com`) and 50five NL endpoints work as well (see [Base URLs](#base-urls)).

## Features

- **Sensors**: Monitor charging status, power consumption, energy usage, and charging log (summary, last log time, last log notification)
- **Switch**: Start and stop charging sessions
- **Buttons**: Control charging station operations (soft/hard reset, unlock connector, block/unblock, refresh status)
- **Multi-channel**: Optional support for stations with multiple connectors (per-channel sensors and switches)
- **Real-time updates**: Automatic polling every 30 seconds; use the Refresh Status button or action for an immediate update
- **Action calls**: Start/stop charging, refresh status, reset, unlock connector, block/unblock (with optional RFID card for start)
- **Two-factor login**: Supports the email verification code that most 50five portals require, optionally read automatically from a Gmail mailbox over IMAP

## Installation

### HACS default repository (Recommended)

1. Make sure [HACS](https://hacs.xyz/) is installed
2. In HACS, search for "EVC-net (Last Mile Solutions)"
3. Open the overflow menu (⋮) and click "Download"
4. In the pop-up, you can select a specific version to install, or leave it empty to install the latest version
5. Click "Download" to install the integration
6. Restart Home Assistant

### HACS custom repository

1. Make sure [HACS](https://hacs.xyz/) is installed
2. Add this repository as a custom repository in HACS:
   - Go to HACS → Integrations → ⋮ (top right) → Custom repositories
   - Add `https://github.com/Platzii/homeassistant-evcnet` as Integration
3. Click Install
4. Restart Home Assistant

### Manual Installation

1. Copy the `custom_components/evcnet` folder to your Home Assistant's `custom_components` directory
2. Restart Home Assistant

A manual installation is replaced when HACS later updates the integration.

## Configuration

1. Go to Settings → Devices & Services
2. Click "+ Add Integration"
3. Search for "EVC-net (Last Mile Solutions)"
4. Enter your credentials:
   - **Base URL**: Default is `https://50five-sbelux.evc-net.com`; pick the one for your country from the [Base URLs](#base-urls)
   - **Email**: Your EVC-net account email
   - **Password**: Your EVC-net account password
   - **Gmail address** / **Gmail app password** (optional): lets the integration read the email verification code itself, see [Fetch the code automatically from Gmail](#fetch-the-code-automatically-from-gmail-imap)
5. If your portal sends an email verification code, enter it when asked (not needed when the Gmail lookup finds it), see [Two-factor authentication](#two-factor-authentication-email-code)
6. (Optional) Configure your RFID card ID:
   - **RFID Card ID**: Your charging card ID (e.g., `ABC12DEF34`), see [Finding Your Card ID](#finding-your-card-id)
   - **Customer ID**: Your customer ID (usually optional)

### Base URLs

- 50five: `https://50five.evc-net.com`
- 50five Germany: `https://50five-sde.evc-net.com`
- 50five UK: `https://50five-suk.evc-net.com`
- 50five NL: `https://50five.evc-net.com` (the former `https://50five-snl.evc-net.com` redirects there since November 2026)
- 50five Belgium: `https://50five-sbelux.evc-net.com`

### Two-factor authentication (email code)

Most 50five portals require an email verification code when logging in. When setting up the integration (or when Home Assistant asks you to re-authenticate), the integration logs in and EVC-net sends a six-digit code to your email address; enter it in the next step.

The session is stored (in Home Assistant's `.storage` folder, not in the config entry) and survives restarts. When it eventually expires, the integration first tries to log in again silently; if EVC-net asks for a new code, Home Assistant shows a **Re-authenticate** notification under Settings → Devices & Services. If you received an earlier code in the meantime, ignore it and use the newest one.

After upgrading from 1.0.x, every existing entry asks to re-authenticate once (also on portals without two-factor authentication).

> **Note**: 50five's terms state that login details may not be shared with third parties. This integration only runs locally on your Home Assistant instance, but use it at your own discretion.

#### Fetch the code automatically from Gmail (IMAP)

The integration can read the code itself from a Google (Gmail) mailbox over IMAP (`imap.gmail.com`), both during setup and whenever the session expires, so no re-authentication is needed. Only Gmail is supported.

1. In the Google account, enable 2-step verification and create an [app password](https://myaccount.google.com/apppasswords). IMAP access is on by default for Google accounts.
2. Enter the Gmail address and the app password in the optional **Gmail address** / **Gmail app password** fields (setup, reconfigure or re-authenticate). Clear the address to turn the feature off.
3. Make sure the EVC-net verification email arrives in the inbox of that Gmail account (your EVC-net account email is that Gmail address, or the email is forwarded to it, see below).

After the login, the integration checks the inbox every 5 seconds for up to 8 minutes and uses the newest six-digit code in an email received after the login. The mailbox is opened read-only: nothing is marked as read, moved or deleted. If no code is found (or it is rejected), you are asked for it as before. The app password is stored in the config entry like the EVC-net password.

**Recommended: use a dedicated Gmail address.** Create a new Google account just for this and forward the EVC-net verification email to it, using a Gmail forwarding address plus a filter on the EVC-net sender (set up under Settings → Forwarding in the account that currently receives the email; Google asks you to confirm the forwarding address first). The filter must leave the message in the inbox of the new account. This keeps the app password away from your personal mailbox.

Using your main mailbox also works, but is not advised. The integration does not filter on the sender: it takes the newest six-digit number in any inbox email received after the login, so another mail with a six-digit number (for example another verification code) that arrives in the same few minutes could be picked up instead, which makes the login fail and you are asked for the code as before. It also gives Home Assistant app-password access to all your email.

### Finding Your Card ID

You have two options to find your RFID card ID:

**Option 1: From Browser**
1. Log in to the EVC-net platform (e.g.: https://50five-sbelux.evc-net.com) using your browser
2. Navigate to Cards
3. Find your Card ID in the table
4. Use this when configuring the integration

**Option 2: Auto-detection**
1. Leave the card ID field blank during setup
2. Enable debug logging (see [Troubleshooting](#troubleshooting))
3. Start a charging session manually (with your RFID card)
4. Wait 30 seconds for the integration to update
5. Check the logs - you'll see: `Auto-detected card_id: YOUR_CARD_ID`
6. The card ID is now cached and you can control charging from HA

## Available Entities

For each charging station, the integration creates the entities below. Entity IDs follow the pattern `<domain>.charge_spot_<station number>_<name>`, for example `switch.charge_spot_1234758409_charging` or `sensor.charge_spot_1234758409_current_power`.

### Sensors
- **Status**: Current charging station status, as text from the portal, in the portal's language (for example `Laden` = charging and `Gereed` = ready on a Dutch portal), so do not compare it with English words in automations; use **Status Code**, **Current Power** or the **Charging** switch instead
- **Status Code**: Raw status code from the charging station (a bitmask, `10000` while a session is running)
- **Total Energy**: Total energy consumed (kWh)
- **Software Version**: Charging station software version
- **Current Power**: Active power draw in kilowatts
- **Session Energy**: Energy consumed in current session (kWh)
- **Session Time**: Duration of current charging session in hours
- **Log Summary**: Number of log entries; attributes include a markdown table of recent sessions (for use in a Markdown card)
- **Last Log Notification** / **Last Log Time**: Latest log entry summary

On stations with multiple connectors (when "Max channels" > 1 in options), sensors are created per channel (e.g. "Ch 1 Status", "Ch 2 Status").

### Switch
- **Charging**: Turn on to start charging, off to stop. The switch is on for as long as a charging session is running (the connector is occupied), even when the car draws no power at that moment. Use **Current Power** to see whether energy is actually flowing.

### Buttons
- **Refresh Status**: Manually trigger an immediate status update from the portal
- **Soft Reset**: Perform a soft reset on the charging station
- **Hard Reset**: Perform a hard reset on the charging station
- **Unlock Connector**: Unlock the connector on the charging station
- **Block**: Block the charging station from use
- **Unblock**: Unblock the charging station to allow use

## Actions

The same operations are available as actions (for use in automations and scripts). Each action targets the charging switch of the station, either by `entity_id` or by `device_id`:

| Action | Description |
|---|---|
| `evcnet.start_charging` | Start a charging session (optional `card_id`) |
| `evcnet.stop_charging` | Stop the current charging session |
| `evcnet.refresh_status` | Fetch the status from the portal immediately |
| `evcnet.soft_reset` | Soft reset the station |
| `evcnet.hard_reset` | Hard reset the station |
| `evcnet.unlock_connector` | Unlock the connector |
| `evcnet.block` | Block the station from use |
| `evcnet.unblock` | Unblock the station |

Example:

```yaml
action: evcnet.stop_charging
target:
  entity_id: switch.your_charging_station_charging # or device_id: 516934b04b9345cb26086fdb88de6467
```

### Using Multiple RFID Cards

The integration supports using different RFID cards for different charging sessions. This is useful when you have multiple vehicles with different charging cards.

Use the `evcnet.start_charging` action to specify which RFID card to use:

```yaml
action: evcnet.start_charging
target:
  entity_id: switch.your_charging_station_charging # or device_id: 516934b04b9345cb26086fdb88de6467
data:
  card_id: "ABC12DEF34"  # Your RFID card ID
```

**Note**: If you don't specify a `card_id` in the action, the integration will use the default card configured in the integration settings.

## Viewing the charging log in a card

To show recent charging sessions in a Markdown card, use the log summary sensor's `log_markdown` attribute. Add a Markdown card with:

```yaml
type: markdown
title: EVC-net Log
content: >-
  {{ state_attr('sensor.your_spot_log_summary', 'log_markdown') }}
```

Replace `your_spot_log_summary` with your actual log summary sensor entity ID (e.g. `sensor.charge_spot_12345_log_summary`).

## Configuration Options

After initial setup, you can modify configuration through the Home Assistant UI:

### Quick Settings (Card ID, Customer ID, Max Channels)

1. Go to **Settings** → **Devices & Services**
2. Find your **EVC-net** integration
3. Click the **Configure** button (⚙️)
4. Update your settings:
   - **RFID Card ID**: Your charging card ID
   - **Customer ID**: Your customer ID (optional)
   - **Max channels**: For stations with multiple connectors, set to 2 or more to create per-channel sensors and switches (e.g. "Ch 1 Charging", "Ch 2 Charging"). Leave at 1 for single-connector stations. Changing this option reloads the integration.

### Change Connection Credentials (URL, Username, Password, Gmail)

To change your base URL, username, password or the Gmail details for the email code:

1. Go to **Settings** → **Devices & Services**
2. Find your **EVC-net** integration
3. Click the **Configure** button (⚙️)
4. Click **"Reconfigure"** at the bottom
5. Update your credentials:
   - **Base URL**: Your EVC-net endpoint
   - **Email**: Your account email
   - **Password**: Leave blank to keep current password
   - **Gmail address**: Clear it to stop reading the email code over IMAP
   - **Gmail app password**: Leave blank to keep the current app password

### Configuration Priority

The integration uses configuration in this order:
1. **Options** (set via Configure button) - highest priority
2. **Initial setup** (set during integration setup)
3. **Auto-detection** (detected from API responses) - fallback

## Troubleshooting

Enable debug logging by adding this to your `configuration.yaml`:

```yaml
logger:
  default: info
  logs:
    custom_components.evcnet: debug
```

Common problems:

- **Home Assistant keeps asking to re-authenticate**: the portal session expired and EVC-net wants a new email code. Enter the newest code, or set up the [Gmail (IMAP) lookup](#fetch-the-code-automatically-from-gmail-imap) so this happens without your input.
- **"Invalid or expired code"**: use the newest code only, and enter it within a few minutes. Restart the authentication to get a fresh one.
- **The Gmail lookup does not find the code**: check that the verification email really arrives in the inbox (not spam, not archived by a filter), that the app password is correct and 2-step verification is on, and look for `Could not read the verification email over IMAP` or `No verification email found within 480 seconds` in the Home Assistant log. The code itself and the credentials are never logged.
- **Base URL errors or a "portal moved" message**: pick your country's URL from the [Base URLs](#base-urls).

## Support

Report issues at: https://github.com/Platzii/homeassistant-evcnet/issues

## License

MIT License

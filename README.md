# EVC-net (Last Mile Solutions) Charging Station Integration for Home Assistant

This custom integration allows you to monitor and control your EVC-net (Last Mile Solutions) charging station through Home Assistant.

## Disclaimer

**Important Notice**: This integration was developed with the assistance of AI tools, as I have little to no prior experience with Python or Home Assistant integration development. While the code has been tested and appears to function correctly, please use it at your own discretion and report any issues you encounter.

**Testing Environment**: This integration has been primarily tested on the 50five (BELUX) endpoint (`50five-sbelux.evc-net.com`) in combination with a Shell Recharge/NewMotion-Enovates EV charger (Home Advanced 3.0). Compatibility with other EVC-net endpoints or charging station models may vary. Users have confirmed that the 50five Germany (`50five-sde.evc-net.com`), 50five UK (`50five-suk.evc-net.com`), 50five (`50five.evc-net.com`) and 50five NL (`50five-snl.evc-net.com`) endpoints work as well.

## Features

- **Sensors**: Monitor charging status, power consumption, energy usage, and charging log (summary, last log time, last log notification)
- **Switch**: Start and stop charging sessions
- **Buttons**: Control charging station operations (soft/hard reset, unlock connector, block/unblock, refresh status)
- **Multi-channel**: Optional support for stations with multiple connectors (per-channel sensors and switches)
- **Real-time updates**: Automatic polling every 30 seconds; use the Refresh Status button or action for an immediate update
- **Action calls**: Start/stop charging, refresh status, reset, unlock connector, block/unblock (with optional RFID card for start)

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

## Configuration

1. Go to Settings → Devices & Services
2. Click "+ Add Integration"
3. Search for "EVC-net (Last Mile Solutions)"
4. Enter your credentials:
   - **Base URL**: Default is `https://50five-sbelux.evc-net.com`
   - **Email**: Your EVC-net account email
   - **Password**: Your EVC-net account password
5. (Optional) Configure your RFID card ID:
   - **RFID Card ID**: Your charging card ID (e.g., `ABC12DEF34`)
   - **Customer ID**: Your customer ID (usually optional)

### Two-factor authentication (email code)

Most 50five portals require an email verification code when logging in. When setting up the integration (or when Home Assistant asks you to re-authenticate), the integration logs in and EVC-net sends a six-digit code to your email address; enter it in the next step.

The session is stored (in Home Assistant's `.storage` folder, not in the config entry) and survives restarts. When it eventually expires, the integration first tries to log in again silently; if EVC-net asks for a new code, Home Assistant shows a **Re-authenticate** notification under Settings → Devices & Services. If you received an earlier code in the meantime, ignore it and use the newest one.

After upgrading from 1.0.x, every existing entry asks to re-authenticate once (also on portals without two-factor authentication).

#### Fetch the code automatically from Gmail (IMAP)

The integration can read the code itself from a Google (Gmail) mailbox over IMAP (`imap.gmail.com`), both during setup and whenever the session expires, so no re-authentication is needed:

1. In the Google account, enable 2-step verification and create an [app password](https://myaccount.google.com/apppasswords). IMAP access is on by default for Google accounts.
2. Enter the Gmail address and the app password in the optional **Gmail address** / **Gmail app password** fields (setup, reconfigure or re-authenticate). Clear the address to turn the feature off.

After the login, the integration checks the inbox every 5 seconds for up to 8 minutes and uses the newest six-digit code in an email received after the login. The mailbox is opened read-only: nothing is marked as read, moved or deleted. If no code is found (or it is rejected), you are asked for it as before. The app password is stored in the config entry like the EVC-net password.

**Recommended: use a dedicated Gmail address.** Create a new Google account just for this and forward the EVC-net verification email to it, using a Gmail forwarding address plus a filter on the EVC-net sender (set up under Settings → Forwarding in the account that currently receives the email; Google asks you to confirm the forwarding address first). The filter must leave the message in the inbox of the new account. This keeps the app password away from your personal mailbox.

Using your main mailbox also works, but is not advised. The integration does not filter on the sender: it takes the newest six-digit number in any inbox email received after the login, so another mail with a six-digit number (for example another verification code) that arrives in the same few minutes could be picked up instead, which makes the login fail and you are asked for the code as before. It also gives Home Assistant app-password access to all your email.

> **Note**: 50five's terms state that login details may not be shared with third parties. This integration only runs locally on your Home Assistant instance, but use it at your own discretion.

A list of known base URLs are:

- 50five: `https://50five.evc-net.com`
- 50five Germany: `https://50five-sde.evc-net.com`
- 50five UK: `https://50five-suk.evc-net.com`
- 50five NL: `https://50five.evc-net.com` (the former `https://50five-snl.evc-net.com` redirects there since November 2026)
- 50five Belgium: `https://50five-sbelux.evc-net.com`

### Finding Your Card ID

You have two options to find your RFID card ID:

**Option 1: From Browser**
1. Log in to the EVC-net platform (e.g.: https://50five-sbelux.evc-net.com) using your browser
2. Navigate to Cards
3. Find your Card ID in the table
4. Use this when configuring the integration

**Option 2: Auto-detection**
1. Leave the card ID field blank during setup
2. Enable debug logging (see Troubleshooting section)
3. Start a charging session manually (with your RFID card)
4. Wait 30 seconds for the integration to update
5. Check the logs - you'll see: `Auto-detected card_id: YOUR_CARD_ID`
6. The card ID is now cached and you can control charging from HA

## Available Entities

For each charging station, the integration creates:

### Sensors
- **Status**: Current charging station status
- **Status Code**: Raw status code from the charging station
- **Total Energy**: Total energy consumed (kWh)
- **Software Version**: Charging station software version
- **Current Power**: Active power draw in kilowatts
- **Session Energy**: Energy consumed in current session (kWh)
- **Session Time**: Duration of current charging session in hours
- **Log Summary**: Number of log entries; attributes include a markdown table of recent sessions (for use in a Markdown card)
- **Last Log Notification** / **Last Log Time**: Latest log entry summary

On stations with multiple connectors (when "Max channels" > 1 in options), sensors are created per channel (e.g. "Ch 1 Status", "Ch 2 Status").

### Switch
- **Charging**: Turn on to start charging, off to stop

### Buttons
- **Refresh Status**: Manually trigger an immediate status update from the portal
- **Soft Reset**: Perform a soft reset on the charging station
- **Hard Reset**: Perform a hard reset on the charging station
- **Unlock Connector**: Unlock the connector on the charging station
- **Block**: Block the charging station from use
- **Unblock**: Unblock the charging station to allow use

## Using Multiple RFID Cards

The integration supports using different RFID cards for different charging sessions. This is useful when you have multiple vehicles with different charging cards.

### Using the Action

You can use the `evcnet.start_charging` action to specify which RFID card to use:

```yaml
action: evcnet.start_charging
target:
  entity_id: switch.your_charging_station_charging # or device_id: 516934b04b9345cb26086fdb88de6467
data:
  card_id: "ABC12DEF34"  # Your RFID card ID
```

**Note**: If you don't specify a `card_id` in the action, the integration will use the default card configured in the integration settings.

### Viewing charging log in a card

To show recent charging sessions in a Markdown card, use the log summary sensor's `log_markdown` attribute. Add a Markdown card with:

```yaml
type: markdown
title: EVC-net Log
content: >-
  {{ state_attr('sensor.your_spot_log_summary', 'log_markdown') }}
```

Replace `your_spot_log_summary` with your actual log summary sensor entity ID (e.g. `sensor.charge_spot_12345_log_summary`).

Other actions are:

```yaml
action: evcnet.stop_charging
```

```yaml
action: evcnet.soft_reset
```

```yaml
action: evcnet.hard_reset
```

```yaml
action: evcnet.unlock_connector
```

```yaml
action: evcnet.block
```

```yaml
action: evcnet.unblock
```

```yaml
action: evcnet.refresh_status
```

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

### Change Connection Credentials (URL, Username, Password)

To change your base URL, username, or password:

1. Go to **Settings** → **Devices & Services**
2. Find your **EVC-net** integration
3. Click the **Configure** button (⚙️)
4. Click **"Reconfigure"** at the bottom
5. Update your credentials:
   - **Base URL**: Your EVC-net endpoint
   - **Email**: Your account email
   - **Password**: Leave blank to keep current password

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

## Support

Report issues at: https://github.com/Platzii/homeassistant-evcnet/issues

## License

MIT License

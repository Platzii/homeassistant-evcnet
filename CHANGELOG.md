# Changelog

All notable changes to this project will be documented in this file.

## [1.1.1] - 2026-12-03

🙏 Thanks to @bartj12 and @TheLastProject for reporting and testing the moved 50five NL portal, and to @stista5 for reporting #49 and #50.

### Fixed
- 50five NL: the portal moved from `50five-snl.evc-net.com` to `50five.evc-net.com`, which made the login fail with "Invalid username or password". The integration now detects the move and asks you to re-authenticate with the new address already filled in (#50).
- The re-authenticate form now also lets you change the base URL.
- Unexpected login responses are no longer reported as an invalid username or password.
- Changing the base URL now also updates the integration's unique ID, so the same account can't be added twice.
- Log summary sensor failed on charging stations with multiple channels.
- Failed actions (start/stop charging, buttons, `evcnet.*` actions) are now reported as errors in the UI and automations instead of only being logged; starting without a card ID shows a clear message.
- The options form now shows the card and customer ID in effect, and clearing a field actually clears it.
- Card ID is no longer logged at info level.
- Changing options no longer relies on an update listener, which stops working in Home Assistant 2026.12.

### Changed
- Requires Home Assistant 2025.8 or newer.
- Internal cleanup: shared base entity, simpler buttons and actions, more tests. Entity IDs, names and actions are unchanged.

## [1.1.0] - 2026-11-29

🙏 A big thank you to @mcostantini70 for the email two-factor authentication implementation (#39), to @bartj12 for testing and fixing the NL login flow, and to @stista-HA for the trusted-device idea (#46).

### Added
- **Email two-factor authentication (OTP)**: the setup, reconfigure and new re-authentication flows ask for the six-digit code sent by EVC-net (#35, #42, #45, #47).
- **Persistent session**: the login session is stored per account in Home Assistant storage and survives restarts; it is deleted when the integration entry is removed.
- When the session expires, the integration first tries a silent password login (works on portals without 2FA or when the device is trusted) and only asks to re-authenticate when a new email code is required.
- The "trust this device" option on the verification page is ticked automatically when present.

### Fixed
- Login failures were silently reported as "No charging spots found"; they now trigger the re-authentication flow.
- Empty responses after a lost session (e.g. after an internet outage) are no longer accepted as valid data (#30).
- Action calls (start/stop charging, resets, …) no longer fail when the portal acknowledges them with an empty response.
- Session time sensor failed for sessions longer than a day (e.g. `1d03:09`) (#29).
- Total energy sensor now updates within 5 minutes instead of up to an hour (#24).
- Adding an already configured account now shows "already configured" instead of an unknown error.
- The charging switch and buttons now become unavailable when updates fail, instead of showing stale data (#49).

### Changed
- Each config entry uses its own HTTP session and cookie jar instead of Home Assistant's shared session.
- Existing entries ask to re-authenticate once after upgrading.

## [1.0.1] - 2026-02-19

### Fixed
- **Refresh status**: The Refresh Status button and `evcnet.refresh_status` service now call the portal GetStatus API before refreshing data; previously they only triggered a coordinator refresh and did not request fresh status from the charger.
- Action services (refresh_status, soft_reset, hard_reset, etc.) are now registered with proper async handlers so the service calls are correctly awaited (fixes "coroutine was never awaited" warning in logs).

### Changed
- Refresh Status button now uses the same base class and execution flow as the other action buttons (API call, settle delay, coordinator refresh).

## [1.0.0] - 2026-02-12

This release introduces multi-channel support and is versioned 1.0.0 to reflect the impact for users with multi-connector charging stations.

🙏 A big shout-out to @nikagl for creating the multi-channel support, log retrieval, refresh status and stop charging features.

### Added
- **Log retrieval**: New sensors show charging log summary, last log time, and last log notification. The log summary sensor exposes a markdown table of recent sessions (usable in a Markdown card).
- **Multi-channel support**: For charging stations with multiple connectors, you can set "Max channels" in the integration options to get per-channel sensors and switches (e.g. "Ch 1 Charging", "Ch 2 Charging"). Single-connector setups are unchanged.
- **Refresh status**: New button and `evcnet.refresh_status` action to trigger an immediate status update from the portal.
- **Stop charging**: New `evcnet.stop_charging` action to stop the current charging session via an automation or script.

### Changed
- Session energy sensor now uses the correct state class for cumulative energy (total_increasing).
- Log data (entries, table, markdown) is attached to the log summary sensor and is not stored in history, avoiding Recorder warnings while keeping the data available for the UI.
- Improved login handling (browser-like headers, retry limit and backoff) for more reliable authentication across different EVC-net endpoints.
- Reduced logging noise: only useful messages at normal level; technical details moved to debug.

## [0.2.1] - 2025-12-10

### Fixed
- Locale-aware parsing of total_energy_usage with proper unit conversion
- Add CONFIG_SCHEMA to satisfy hassfest validation

## [0.2.0] - 2025-12-09

### Added
- Button entities for charging spot control: soft & hard reset, unlock connector, block & unblock (#8, @nikagl)

### Fixed
- Respect SERVERID cookie from evcnet to maintain session persistence after Home Assistant restart (#11, @fredericvl)

## [0.1.0] - 2025-11-13

### Added
- Action call `evcnet.start_charging` which supports an optional `card_id` parameter
- Changelog

## [0.0.10] - 2025-10-24

### Fixed
- Release workflow write permissions

## [0.0.9] - 2025-10-24

### Added
- GitHub Actions release workflow
- GitHub Actions validate workflow

### Fixed
- Default value for total_energy_usage should be an integer
- Translations placement for reconfigure flow
- Manifest keys sorting

## [0.0.8] - 2025-10-22

### Changed
- Removed autodetect customer_id logic

## [0.0.7] - 2025-10-22

### Changed
- Improved logging consistency
- Removed unnecessary fallback logic

### Fixed
- Update entity state on failed charging transactions
- Default channel is 1

## [0.0.6] - 2025-10-22

### Changed
- Refactored constants, switch is_on and extra_state_attributes logic

## [0.0.5] - 2025-10-21

### Changed
- Use hours (decimal) instead of minutes for session time
- Improved logging

### Fixed
- Switch logic after renaming 'overview' to 'status'
- Password logging removed

## [0.0.4] - 2025-10-21

### Added
- Disclaimer to README

### Fixed
- Properly parse transaction time
- Deprecation warnings and error handling
- Configuration validation on setup

## [0.0.3] - 2025-10-21

### Fixed
- Deprecation warnings in reconfigure flow

## [0.0.2] - 2025-10-21

### Added
- Options flow for updating card ID and customer ID
- Translation support

### Changed
- Removed unused constants

## [0.0.1] - 2025-10-21

### Added
- Initial release
- Sensor platform for monitoring charging status
- Switch platform for starting/stopping charging sessions
- Config flow for integration setup
- Auto-detection of RFID card ID

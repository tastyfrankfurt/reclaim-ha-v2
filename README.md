# Reclaim Energy heat pump for Home Assistant

[![CI](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/validate.yaml/badge.svg)](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/validate.yaml)
[![HACS](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/hacs.yml/badge.svg)](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/hacs.yml)
[![Hassfest](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/hassfest.yml/badge.svg)](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/hassfest.yml)
[![Security](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/codeql.yaml/badge.svg)](https://github.com/tastyfrankfurt/reclaim-ha-v2/actions/workflows/codeql.yaml)
[![Release](https://img.shields.io/github/v/release/tastyfrankfurt/reclaim-ha-v2?sort=semver)](https://github.com/tastyfrankfurt/reclaim-ha-v2/releases)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories/)
[![License: MIT](https://img.shields.io/github/license/tastyfrankfurt/reclaim-ha-v2)](LICENSE)

A Home Assistant integration for Reclaim Energy heat pump hot water systems
with the wifi-enabled **v2 controller**.

This project has nothing to do with Reclaim.

This is an unofficial, community project. It is not made, endorsed or
supported by Reclaim Energy. "Reclaim Energy" is used only to say which
hardware it works with.

## What you get

| Entity | Default | Notes |
| --- | --- | --- |
| Water heater | on | Tank temperature and operating mode in one card |
| Tank temperature, ambient temperature | on | |
| Power (W) | on | |
| Energy (kWh) | on | Worked out from power, ready for the Energy dashboard |
| Run status | on | Off, On, Boost, Legionella cycle, Purging, ... |
| Heating | on | Whether the compressor is running |
| Boost | on | Switch |
| Operating mode | on | Modes 1 to 8 |
| Other temperatures, current, compressor hours/starts, fan/pump/compressor speed | off | Enable in the entity settings |
| Timer settings for modes 5 to 8 | off | Start times (whole hours), lengths and temperature thresholds |

Entities show as unavailable while the cloud connection is down. Diagnostics
can be downloaded from the device page (the device ID and certificate are
redacted).

### Energy

The Energy sensor adds up the power readings using the trapezoidal rule.
Readings arrive every 30 seconds while heating and every 5 minutes when idle.
Gaps of more than 10 minutes, and any time the connection is down, are not
counted. The total is saved and survives restarts. Add it under
**Settings › Dashboards › Energy › Individual devices**.

### Dashboard card

The integration comes with a dashboard card. Go to **Edit dashboard › Add card**
and pick **Reclaim heat pump** from the list. It finds your heat pump's
entities by itself and shows:

- side by side: today (tank temperature and power now, energy used today) and
  power and tank temperature over the last 24 hours, at full detail
- a date picker for earlier data: pick a day, week, month or custom range, or
  step back with its arrows, and the tank temperature and energy graphs and the
  energy total follow it

The card editor lets you change the title, the hours in the recent graph, the
heat pump (if you have more than one) and the entities. It's built from cards
that come with Home Assistant, so there's nothing extra to install. If the card
isn't in the list straight after installing or updating, restart Home Assistant
and refresh the browser.

The date picker graphs use Home Assistant's long-term statistics, which are
kept for good but only as hourly figures, so a picked day shows the hourly
mean, min and max rather than every reading. The last 24 hours graph uses the
full history. Statistics start when the integration is installed, so earlier
dates are empty.

If you'd rather build your own, [`examples/dashboard-card.yaml`](examples/dashboard-card.yaml)
has the same layout as plain YAML to paste into a manual card.

## How it connects

The v2 controller has no local API. It talks to the manufacturer's AWS IoT
service in Sydney, and this integration does the same:

1. During setup it requests a client certificate from AWS IoT, using the same
   anonymous Amazon Cognito identity the official app uses. This happens once;
   the certificate is stored in the config entry.
2. It keeps an MQTT (TLS, port 8883) connection open, subscribes to the
   controller's status topic, and asks for all values every 30 s or 5 min.
3. Settings changes are sent as register writes; the controller confirms each one.

The only thing you enter is the 17 digit device ID. Anyone who knows that ID
can talk to your heat pump through the vendor's cloud, so keep it private.

## Install

### HACS

1. HACS › three dots › **Custom repositories**
2. Add `https://github.com/tastyfrankfurt/reclaim-ha-v2`, category **Integration**
3. Download **Reclaim Energy Heat Pump**, then restart Home Assistant

### Manual

Copy `custom_components/reclaim_heatpump` into your Home Assistant
`config/custom_components` folder and restart.

### Set up

**Settings › Devices & services › Add integration › Reclaim Energy Heat Pump**,
then enter the device ID from the sticker on the controller or the manual.
Setup waits up to 30 seconds for the heat pump to answer.

Requires Home Assistant 2025.2 or newer. The integration icon shows from 2026.3.

## Development

```sh
pip install -r requirements_test.txt ruff
# use the dependency versions Home Assistant itself pins
pip install -r requirements_test.txt -c "$(python -c "from importlib.metadata import distribution; print(distribution('homeassistant').locate_file('homeassistant/package_constraints.txt'))")"
ruff check . && ruff format --check .
pytest
```

The `api` package has no Home Assistant imports and can be used on its own.

### Security scanning

- **Security** (`.github/workflows/codeql.yaml`) runs CodeQL on the Python
  code and the workflows, Bandit on the integration (fails on medium or higher
  severity) and pip-audit on the CI environment (advisory, listed in the job
  summary). It runs on every PR, on pushes to `main` and weekly. Findings show
  under Security > Code scanning.
- **Dependency review** (`.github/workflows/dependency-review.yaml`) fails a PR
  that adds a dependency with a known moderate-or-worse vulnerability.
- **Dependabot** (`.github/dependabot.yml`) opens weekly PRs for
  `requirements_test.txt` and the GitHub Actions in use. It does not read
  `manifest.json`, so the `aiomqtt` requirement there is bumped by hand.

### Releasing

Bump `version` in `custom_components/reclaim_heatpump/manifest.json` and push to
`main`. When lint, the tests and hassfest pass, the Validate and release workflow tags `v<version>` and
publishes a GitHub release (with a zip of the integration). Optional release
notes go in `.github/release-notes/v<version>.md`; otherwise GitHub generates
them from the commits.

## Credits

Thanks to David Collett, whose
[reclaimenergy](https://github.com/david-collett/reclaimenergy) project first
documented how the v2 controller talks to the cloud. This is an independent
implementation; none of its code is used here.

## License

MIT

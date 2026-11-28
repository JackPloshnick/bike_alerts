# bike_alerts
Uses Garmin Connect and Google Sheets to send me an email when I need to do bike maintenance.

Runs via a daily github workflow. All cycling activities count toward thresholds.

Currently works for: 
- wax chain
- charge di2
- refill sealant

## Garmin setup
Garmin has no personal API key, so this uses the unofficial [garminconnect](https://github.com/cyberjunky/python-garminconnect) library with a saved login token.

1. Run once locally (asks for your Garmin email, password and MFA code if enabled):
   `uv run get_garmin_token.py`
2. Save the token as a GitHub secret:
   `gh secret set GARMINTOKENS < .garminconnect/garmin_tokens.json`
3. For local runs, put `GARMINTOKENS=<contents of that file>` in `.env`.

The token refreshes itself on each run. If the job ever fails with an auth error, repeat steps 1–2.

The old Strava code (`functions/strava_api.py`) is kept but no longer used by `pipeline.py`.

# Run once locally (and again only if the token ever stops working):
#   uv run get_garmin_token.py
# Then save the token as a GitHub secret:
#   gh secret set GARMINTOKENS < .garminconnect/garmin_tokens.json
from getpass import getpass
from garminconnect import Garmin

TOKEN_DIR = ".garminconnect"

client = Garmin(
    input("Garmin email: "),
    getpass("Garmin password: "),
    prompt_mfa=lambda: input("MFA code: "),
)
client.login(TOKEN_DIR)
print(f"Saved token to {TOKEN_DIR}/garmin_tokens.json")


import json
import urllib.parse
import urllib.request
import urllib.error
from pathlib import Path

# Load key locally
env = Path(".env").read_text(encoding="utf-8")
api_key = next(
    line.split("=", 1)[1].strip()
    for line in env.splitlines()
    if line.startswith("DATA_GOV_IN_API_KEY=")
)

resource_id = "c967fe8f-69c4-42df-8afc-8a2c98057437"

params = urllib.parse.urlencode({
    "api-key": api_key,
    "format": "json",
    "limit": 1,
    "offset": 0
})

url = f"https://api.data.gov.in/resource/{resource_id}?{params}"

print("Testing OGD API...")
print("Resource ID:", resource_id)

request = urllib.request.Request(
    url,
    headers={"User-Agent": "SoilIntelligenceIndia/1.0"}
)

try:
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read().decode("utf-8")
        print("\nHTTP STATUS:", response.status)
        print("SERVER HEADERS:")
        print(dict(response.headers))
        print("\nRESPONSE:")
        print(json.dumps(json.loads(body), indent=2))

except urllib.error.HTTPError as error:
    print("\nHTTP STATUS:", error.code)
    print("SERVER RESPONSE:")
    print(error.read().decode("utf-8", errors="replace"))

except Exception as error:
    print("\nERROR:", type(error).__name__)
    print(str(error))

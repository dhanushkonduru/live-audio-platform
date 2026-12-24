"""Upload LiveKit Cloud credentials from the ignored infra/.env file."""

from pathlib import Path
import subprocess
import sys


PROJECT = "live-audio-platform-dk19"
ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = ROOT / "infra" / ".env"
SECRET_NAMES = {
    "LIVEKIT_API_KEY": "relay-livekit-api-key",
    "LIVEKIT_API_SECRET": "relay-livekit-api-secret",
}


def main() -> int:
    values: dict[str, str] = {}
    for line in ENV_FILE.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("\"'")

    missing = [key for key in SECRET_NAMES if not values.get(key)]
    if missing:
        print("Missing LiveKit values in infra/.env: " + ", ".join(missing), file=sys.stderr)
        return 1

    for env_name, secret_name in SECRET_NAMES.items():
        result = subprocess.run(
            [
                "gcloud",
                "secrets",
                "versions",
                "add",
                secret_name,
                "--project=" + PROJECT,
                "--data-file=-",
            ],
            input=values[env_name].encode(),
            capture_output=True,
        )
        if result.returncode:
            print("Failed to update Secret Manager secret " + secret_name, file=sys.stderr)
            return result.returncode
        print("Updated " + secret_name)

    update = subprocess.run(
        [
            "gcloud",
            "run",
            "services",
            "update",
            "relay-audio-api",
            "--project=" + PROJECT,
            "--region=us-central1",
            "--update-secrets=LIVEKIT_API_KEY=relay-livekit-api-key:latest,LIVEKIT_API_SECRET=relay-livekit-api-secret:latest",
            "--quiet",
        ],
        capture_output=True,
        text=True,
    )
    if update.returncode:
        print("Secrets were stored, but Cloud Run revision update failed.", file=sys.stderr)
        return update.returncode
    print("Cloud Run was updated to load the new secret versions.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

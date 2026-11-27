import os
import secrets
import sys
from pathlib import Path

SECRET_FILE = Path("/var/lib/reelshelf/jwt-secret")


def main() -> None:
    """Load the local signing key and start the requested process."""
    command = sys.argv[1:]
    if not command:
        raise SystemExit("Expected a command to run.")

    # An explicitly configured secret takes precedence over the local volume.
    if not os.environ.get("REELSHELF_JWT_SECRET"):
        # The migration service starts first and owns key initialization.
        if command[0] == "alembic" and not SECRET_FILE.exists():
            temporary_file = SECRET_FILE.with_suffix(".tmp")

            # Restrict the new file to its owner before writing the secret.
            os.umask(0o077)
            temporary_file.write_text(secrets.token_urlsafe(48), encoding="utf-8")
            temporary_file.replace(SECRET_FILE)

        os.environ["REELSHELF_JWT_SECRET"] = SECRET_FILE.read_text(
            encoding="utf-8"
        ).strip()

    # Replace this process so Alembic or Uvicorn receives Docker signals directly.
    os.execvp(command[0], command)


if __name__ == "__main__":
    main()

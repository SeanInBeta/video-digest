# /// script
# requires-python = ">=3.10"
# dependencies = ["keyring>=24"]
# ///
"""Store, check, verify, or delete the Supadata API key in Windows Credential Manager.

Run this in YOUR OWN terminal (PowerShell / Windows Terminal), not through Claude,
so the key never appears in a chat transcript. `uv run` installs `keyring` automatically.

  uv run setup_key.py            # prompt for the key (hidden input) and store it
  uv run setup_key.py --check    # report where a key is found (never prints it)
  uv run setup_key.py --verify   # call Supadata /me and show plan + credit usage
  uv run setup_key.py --delete   # remove the stored key
"""

from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # keep the skill folder free of __pycache__
sys.path.insert(0, str(Path(__file__).resolve().parent))
from supadata_client import ENV_VAR, KEYRING_SERVICE, KEYRING_USER, SupadataClient, SupadataError, get_api_key  # noqa: E402


def need_keyring():
    try:
        import keyring  # type: ignore
        return keyring
    except ImportError:
        print("The 'keyring' package is missing. Run this script with uv, which installs it automatically:\n"
              f'  uv run "{Path(__file__).resolve()}"', file=sys.stderr)
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--check", action="store_true")
    g.add_argument("--verify", action="store_true")
    g.add_argument("--delete", action="store_true")
    args = ap.parse_args()

    if args.check:
        try:
            import keyring  # type: ignore
            in_vault = bool(keyring.get_password(KEYRING_SERVICE, KEYRING_USER))
        except Exception:
            in_vault = False
        in_env = bool(os.environ.get(ENV_VAR, "").strip())
        print(f"Credential Manager: {'stored' if in_vault else 'missing'}")
        print(f"{ENV_VAR}: {'set' if in_env else 'unset'}")
        sys.exit(0 if (in_vault or in_env) else 1)

    if args.verify:
        try:
            info = SupadataClient(get_api_key(), timeout=30).me()
        except SupadataError as e:
            print(f"Verification failed: {e}", file=sys.stderr)
            sys.exit(1)
        except Exception as e:
            print(f"Verification failed: {e}", file=sys.stderr)
            sys.exit(1)
        used, cap = info.get("usedCredits"), info.get("maxCredits")
        print(f"Key OK. Plan: {info.get('plan')}  Credits used: {used} / {cap}")
        sys.exit(0)

    keyring = need_keyring()

    if args.delete:
        try:
            keyring.delete_password(KEYRING_SERVICE, KEYRING_USER)
            print("Deleted the stored Supadata key.")
        except Exception:
            print("No stored key to delete.")
        sys.exit(0)

    if not sys.stdin.isatty():
        print("Warning: this terminal may not hide input. Use PowerShell or Windows Terminal.", file=sys.stderr)
    key = getpass.getpass("Supadata API key (input hidden): ").strip()
    if not key:
        print("No key entered; nothing stored.", file=sys.stderr)
        sys.exit(1)
    keyring.set_password(KEYRING_SERVICE, KEYRING_USER, key)
    print(f"Stored in Windows Credential Manager ({KEYRING_USER}@{KEYRING_SERVICE}). Test it with:\n"
          f'  uv run "{Path(__file__).resolve()}" --verify')


if __name__ == "__main__":
    main()

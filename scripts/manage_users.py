"""Create a user and company role membership for a local deployment.

Run this command from the project root before enabling production authentication.
The password is entered interactively and is never placed in shell history.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

from app.auth import ROLE_LEVEL, create_user_membership, initialize_auth
from app.database import initialize


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    parser.add_argument("--company-id", required=True)
    parser.add_argument("--role", choices=sorted(ROLE_LEVEL), default="senior_manager")
    args = parser.parse_args()

    password = getpass.getpass("New password (minimum 12 characters): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        print("ERROR: Passwords do not match.", file=sys.stderr)
        return 1
    try:
        # PostgreSQL account creation uses a separate, short-lived provisioner
        # service. The runtime app container never receives that connection URL.
        if not os.getenv("DATABASE_PROVISIONER_URL"):
            initialize()
            initialize_auth()
        user_id = create_user_membership(
            email=args.email,
            full_name=args.full_name,
            password=password,
            company_id=args.company_id,
            role=args.role,
        )
        print(
            f"User {user_id} is ready with role {args.role!r} "
            f"in company {args.company_id!r}."
        )
        print("No password or bearer token was written to output.")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

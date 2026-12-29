import argparse
import getpass
import re
import secrets
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from psycopg import sql
from sqlalchemy import select, text
from sqlalchemy.engine import make_url

from app.core.config import ENV_FILE, settings
from app.core.security import hash_password
from app.platform.codes import matching_step, new_secret, setup_address
from app.platform.db import PLATFORM_ROLE
from app.platform.models import Owner
from app.db.session import APP_ROLE, OwnerSession, owner_engine
from app.models.office import Office, User
from app.schemas.user import EMAIL_PATTERN, password_problem
from app.services.default_lists import add_default_lists
from app.services.new_office import add_admin_user, fill_new_office, make_office


def ask_password(email: str, name: str) -> str:
    while True:
        password = getpass.getpass("Password: ")
        problem = password_problem(password, email, name)
        if problem:
            print(f"{problem}.")
            continue
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            continue
        return password


def admin_problem(db, name: str, email: str) -> str | None:
    """The checks the API makes, so the command cannot create a user who can never log in."""
    if not 0 < len(name) <= 200:
        return "The name must be 1 to 200 characters."
    if len(email) > 254 or not re.match(EMAIL_PATTERN, email):
        return "This is not a valid email address."
    if db.scalar(select(User.id).where(User.email == email)) is not None:
        return "A user with this email already exists."
    return None


def create_admin(office_name: str, name: str, email: str, new_office: bool = False) -> int:
    office_name, name, email = office_name.strip(), name.strip(), email.strip().lower()
    with OwnerSession() as db:
        problem = admin_problem(db, name, email)
        if not office_name:
            problem = "The office name is empty."
        if problem:
            print(problem)
            return 1
        same_name = db.scalars(select(Office.id).where(Office.name == office_name)).all()
        if same_name and not new_office:
            print(f"An office with this name already exists (id: {', '.join(map(str, same_name))}).\n"
                  "To add an admin to it use add-admin --office-id; for a second office with the same "
                  "name add --new-office.")
            return 1
        password = ask_password(email, name)
        office = make_office(office_name)
        db.add(office)
        db.flush()
        user = fill_new_office(db, office, name, email, password, must_change_password=False)
        db.commit()
        print(f"Created office '{office.name}' (id: {office.id}) and admin {user.email}.")
    return 0


def add_admin(office_id: uuid.UUID, name: str, email: str) -> int:
    """Another admin for an existing office; also the way to repair one that has none."""
    name, email = name.strip(), email.strip().lower()
    with OwnerSession() as db:
        office = db.get(Office, office_id)
        problem = "No office has this id." if office is None else admin_problem(db, name, email)
        if problem:
            print(problem)
            return 1
        user = add_admin_user(db, office.id, name, email, ask_password(email, name), must_change_password=False)
        db.commit()
        print(f"Added admin {user.email} to office '{office.name}'.")
    return 0


def seed_lists() -> int:
    with OwnerSession() as db:
        offices = db.scalars(select(Office).order_by(Office.created_at, Office.id)).all()
        for office in offices:
            added = add_default_lists(db, office.id)
            print(f"{office.name}: added {added} list item(s).")
        db.commit()
    return 0


def setup_app_user(env_file: Path = ENV_FILE) -> int:
    """Give the web app and the owner pages their own database logins, and write them to .env.
    Run again to change the passwords."""
    if owner_engine.dialect.name != "postgresql":
        print("Only PostgreSQL has database users.")
        return 1
    names = {"APP_DATABASE_URL": APP_ROLE, "PLATFORM_DATABASE_URL": PLATFORM_ROLE}
    new_lines = []
    with owner_engine.begin() as connection:
        for variable, role in names.items():
            if connection.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": role}) is None:
                print("The database is not up to date. Run first: alembic upgrade head")
                return 1
            password = secrets.token_urlsafe(32)
            connection.connection.cursor().execute(
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}").format(sql.Identifier(role), sql.Literal(password)))
            url = make_url(settings.database_url).set(username=role, password=password)
            new_lines.append(f"{variable}={url.render_as_string(hide_password=False)}")
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.exists() else []
    lines = [line for line in lines if line.split("=")[0] not in names]
    env_file.write_text("\n".join([*lines, *new_lines]) + "\n", encoding="utf-8")
    env_file.chmod(0o600)
    print(f"Done: the logins are in {env_file.name}. Restart the server to use them.")
    return 0


def create_owner(name: str, email: str) -> int:
    """A login for the owner pages (/owner). It has nothing to do with the users of an office."""
    name, email = name.strip(), email.strip().lower()
    if not 0 < len(name) <= 200 or len(email) > 254 or not re.match(EMAIL_PATTERN, email):
        print("The name or the email address is not valid.")
        return 1
    with OwnerSession() as db:
        if db.scalar(select(Owner.id).where(Owner.email == email)) is not None:
            print("An owner with this email already exists.")
            return 1
        password, secret = ask_password(email, name), new_secret()
        print("\nAdd this key to an app like Google Authenticator (Add > Enter a setup key > Time based):\n"
              f"\n    {' '.join(secret[i:i + 4] for i in range(0, len(secret), 4))}\n\n"
              f"or open this address on the phone:\n    {setup_address(secret, email)}\n")
        step = matching_step(secret, input("Then type the 6-digit code it shows: ").strip(), after=0)
        if step is None:
            print("Wrong code. Nothing was saved: check the clock of the phone and start again.")
            return 1
        db.add(Owner(name=name, email=email, password_hash=hash_password(password), code_secret=secret,
                     last_code_step=step, created_at=datetime.now(timezone.utc)))
        db.commit()
    print(f"Created the owner {email}. Log in at /owner/ with the next code of the app.")
    return 0


def seed_demo(email: str, yes: bool = False) -> int:
    # Imported here: it loads the whole web app, which the other commands do not need.
    from app.demo_seed import seed_demo as run

    summary = run(email, yes)
    print(summary)
    return 1 if summary.startswith("Nothing added") else 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="Create an office and its first admin user")
    admin.add_argument("--office-name", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--email", required=True)
    admin.add_argument("--new-office", action="store_true",
                       help="Create the office even if one with this name exists")
    extra = commands.add_parser("add-admin", help="Add an admin to an existing office")
    extra.add_argument("--office-id", required=True, type=uuid.UUID)
    extra.add_argument("--name", required=True)
    extra.add_argument("--email", required=True)
    commands.add_parser("seed-lists", help="Add the default expense categories to every office that lacks them")
    commands.add_parser("setup-app-user", help="Create the limited database logins of the web app and the owner pages, and save them in .env")
    owner = commands.add_parser("create-owner", help="Create a login for the owner pages")
    owner.add_argument("--name", required=True)
    owner.add_argument("--email", required=True)
    demo = commands.add_parser("seed-demo", help="Fill one office with Arabic sample data for demos")
    demo.add_argument("--email", required=True, help="Admin of the office to fill")
    demo.add_argument("--yes", action="store_true", help="Do not ask to type the office name (for scripts)")
    args = parser.parse_args()
    if args.command == "create-admin":
        return create_admin(args.office_name, args.name, args.email, args.new_office)
    if args.command == "add-admin":
        return add_admin(args.office_id, args.name, args.email)
    if args.command == "seed-lists":
        return seed_lists()
    if args.command == "create-owner":
        return create_owner(args.name, args.email)
    if args.command == "setup-app-user":
        return setup_app_user()
    if args.command == "seed-demo":
        return seed_demo(args.email, args.yes)
    return 1


if __name__ == "__main__":
    sys.exit(main())

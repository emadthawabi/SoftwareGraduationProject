import argparse
import getpass
import re
import sys
import uuid

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.audit import AuditAction
from app.models.office import Office, User, UserRole
from app.services.audit import snapshot, write_audit
from app.schemas.user import EMAIL_PATTERN, password_problem
from app.services.default_lists import add_default_lists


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


def new_admin(db, office: Office, name: str, email: str, password: str) -> User:
    user = User(
        office_id=office.id,
        name=name,
        email=email,
        role=UserRole.admin,
        password_hash=hash_password(password),
        must_change_password=False,
    )
    db.add(user)
    db.flush()
    write_audit(db, office_id=office.id, user_id=None, table_name="users", record_id=user.id,
                action=AuditAction.create, after=snapshot(user))
    return user


def create_admin(office_name: str, name: str, email: str, new_office: bool = False) -> int:
    office_name, name, email = office_name.strip(), name.strip(), email.strip().lower()
    with SessionLocal() as db:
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
        office = Office(name=office_name)
        db.add(office)
        db.flush()
        user = new_admin(db, office, name, email, password)
        add_default_lists(db, office.id)
        db.commit()
        print(f"Created office '{office.name}' (id: {office.id}) and admin {user.email}.")
    return 0


def add_admin(office_id: uuid.UUID, name: str, email: str) -> int:
    """Another admin for an existing office; also the way to repair one that has none."""
    name, email = name.strip(), email.strip().lower()
    with SessionLocal() as db:
        office = db.get(Office, office_id)
        problem = "No office has this id." if office is None else admin_problem(db, name, email)
        if problem:
            print(problem)
            return 1
        user = new_admin(db, office, name, email, ask_password(email, name))
        db.commit()
        print(f"Added admin {user.email} to office '{office.name}'.")
    return 0


def seed_lists() -> int:
    with SessionLocal() as db:
        offices = db.scalars(select(Office).order_by(Office.created_at, Office.id)).all()
        for office in offices:
            added = add_default_lists(db, office.id)
            print(f"{office.name}: added {added} list item(s).")
        db.commit()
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
    if args.command == "seed-demo":
        return seed_demo(args.email, args.yes)
    return 1


if __name__ == "__main__":
    sys.exit(main())

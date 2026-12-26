import argparse
import getpass
import sys

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.audit import AuditAction
from app.models.office import Office, User, UserRole
from app.services.audit import snapshot, write_audit
from app.services.default_lists import add_default_lists

MIN_PASSWORD_LENGTH = 8


def ask_password() -> str:
    while True:
        password = getpass.getpass("Password: ")
        if len(password) < MIN_PASSWORD_LENGTH:
            print(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
            continue
        if password != getpass.getpass("Repeat password: "):
            print("Passwords do not match.")
            continue
        return password


def create_admin(office_name: str, name: str, email: str) -> int:
    email = email.strip().lower()
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.email == email)) is not None:
            print("A user with this email already exists.")
            return 1
        password = ask_password()
        office = Office(name=office_name)
        db.add(office)
        db.flush()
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
        add_default_lists(db, office.id)
        db.commit()
        print(f"Created office '{office.name}' and admin {user.email}.")
    return 0


def seed_lists() -> int:
    with SessionLocal() as db:
        offices = db.scalars(select(Office).order_by(Office.created_at, Office.id)).all()
        for office in offices:
            added = add_default_lists(db, office.id)
            print(f"{office.name}: added {added} list item(s).")
        db.commit()
    return 0


def seed_demo(email: str | None) -> int:
    # Imported here: it loads the whole web app, which the other commands do not need.
    from app.demo_seed import seed_demo as run

    print(run(email))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="Create an office and its first admin user")
    admin.add_argument("--office-name", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--email", required=True)
    commands.add_parser("seed-lists", help="Add the default expense categories to every office that lacks them")
    demo = commands.add_parser("seed-demo", help="Fill one office with Arabic sample data for demos")
    demo.add_argument("--email", help="Admin of the office to fill (needed when there are several offices)")
    args = parser.parse_args()
    if args.command == "create-admin":
        return create_admin(args.office_name, args.name, args.email)
    if args.command == "seed-lists":
        return seed_lists()
    if args.command == "seed-demo":
        return seed_demo(args.email)
    return 1


if __name__ == "__main__":
    sys.exit(main())

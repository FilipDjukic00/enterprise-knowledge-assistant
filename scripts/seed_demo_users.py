from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import Role, User
from app.db.session import get_engine

DEMO_USERS = [
    ("employee@fincore.local", "Employee"),
    ("risk.analyst@fincore.local", "Risk Analyst"),
    ("admin@fincore.local", "Admin"),
]


def prompt_password(email: str) -> str:
    """Prompt for a password without displaying it."""
    while True:
        password = getpass(f"Enter password for {email}: ")
        confirmation = getpass("Confirm password: ")

        if not password:
            print("Password cannot be empty.")
            continue

        if password != confirmation:
            print("Passwords do not match.")
            continue

        return password


def seed_demo_users() -> None:
    """Create demo users if they do not already exist."""

    with Session(get_engine()) as db:
        with db.begin():
            roles = {role.name: role for role in db.scalars(select(Role)).all()}

            required_roles = {role_name for _, role_name in DEMO_USERS}
            missing_roles = required_roles - roles.keys()

            if missing_roles:
                raise RuntimeError(f"Missing roles in database: {sorted(missing_roles)}")

            for email, role_name in DEMO_USERS:
                existing_user = db.scalar(select(User).where(User.email == email))

                if existing_user:
                    print(f"User already exists: {email}")
                    continue

                password = prompt_password(email)

                user = User(
                    email=email,
                    password_hash=hash_password(password),
                    role_id=roles[role_name].id,
                    is_active=True,
                )

                db.add(user)
                print(f"Created user: {email} ({role_name})")

    print("Demo user seeding completed.")


if __name__ == "__main__":
    seed_demo_users()

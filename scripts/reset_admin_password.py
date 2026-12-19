from getpass import getpass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import User
from app.db.session import get_engine


def reset_admin_password() -> None:
    """Reset the password of the existing Admin account."""

    email = "admin@fincore.local"

    password = getpass("Enter new Admin password: ")
    confirmation = getpass("Confirm new Admin password: ")

    if not password:
        print("Password cannot be empty.")
        return

    if password != confirmation:
        print("Passwords do not match.")
        return

    with Session(get_engine()) as db:
        with db.begin():
            admin = db.scalar(select(User).where(User.email == email))

            if admin is None:
                print(f"Admin account not found: {email}")
                return

            admin.password_hash = hash_password(password)

    print("Admin password successfully updated.")


if __name__ == "__main__":
    reset_admin_password()

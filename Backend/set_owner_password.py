from getpass import getpass

from airline_api.app import create_app
from airline_api import db
from airline_api.security import hash_password


def main():
    print("\n=== SkyReserve Owner Password Setup ===")
    print("This password is separate from administrator login passwords.")
    print("Password input will remain hidden.\n")

    password = getpass("Enter a new Owner Password: ")

    if len(password) < 12 or len(password) > 128:
        print("Password must contain between 12 and 128 characters.")
        return

    confirmation = getpass("Confirm Owner Password: ")

    if password != confirmation:
        print("Passwords do not match. Nothing was saved.")
        return

    app = create_app()

    try:
        with app.app_context():
            with db.get_db() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT 1 FROM owner_security WHERE security_id = 1"
                    )
                    if cur.fetchone():
                        print("An Owner Password is already configured.")
                        print("Nothing was changed.")
                        return

                    cur.execute(
                        """
                        INSERT INTO owner_security (security_id, password_hash)
                        VALUES (1, %s)
                        """,
                        (hash_password(password),),
                    )

            print("\nOwner Password configured successfully.")
            print("Only its secure hash is stored in the database.")
    finally:
        db.close_pool(app)


if __name__ == "__main__":
    main()

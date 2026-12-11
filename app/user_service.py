
"""Microsoft user identity persistence service."""

from sqlalchemy import select
from sqlalchemy.dialects.mysql import insert

from app.database import SessionLocal
from app.models import User


class UserService:
    """Manage authenticated Microsoft user records."""

    @staticmethod
    def get_or_create_user(profile: dict) -> User:
        """Persist a Microsoft profile and return its user record."""

        ms_email = (
            profile.get("mail")
            or profile.get("userPrincipalName")
            or ""
        ).strip().lower()

        if (
            not ms_email
            or ms_email.count("@") != 1
            or not all(ms_email.split("@"))
            or any(char.isspace() for char in ms_email)
            or len(ms_email) > 320
        ):
            raise ValueError(
                "Microsoft profile contains an invalid email address."
            )

        display_name = profile.get("displayName") or None

        with SessionLocal.begin() as session:
            statement = insert(User).values(
                ms_email=ms_email,
                display_name=display_name,
            )

            statement = statement.on_duplicate_key_update(
                display_name=statement.inserted.display_name,
            )

            session.execute(statement)

            user = session.execute(
                select(User).where(
                    User.ms_email == ms_email
                )
            ).scalar_one()

        return user

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_password
from app.config import get_required_env
from app.db.models import User
from app.db.session import get_engine


def main() -> None:
    seed_password = get_required_env("SEED_PASSWORD")
    users = (
        User(name="CampusIQ Admin", email="admin@campusiq.demo", role="admin"),
        User(name="CampusIQ Faculty", email="faculty@campusiq.demo", role="faculty"),
        User(
            name="CampusIQ Student",
            email="student@campusiq.demo",
            role="student",
            department="CSE",
            semester=2,
        ),
    )

    with Session(get_engine()) as session:
        for user in users:
            exists = session.scalar(select(User.id).where(User.email == user.email))
            if exists is None:
                user.password_hash = hash_password(seed_password)
                session.add(user)
        session.commit()


if __name__ == "__main__":
    main()

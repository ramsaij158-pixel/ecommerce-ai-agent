from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from backend.database.models import AdminUser, Base
from backend.services.auth_service import authenticate_admin, set_admin_credentials


def test_admin_credentials_survive_database_reconnect(tmp_path):
    database_path = tmp_path / "persistent-auth.db"
    database_url = f"sqlite:///{database_path}"

    first_engine = create_engine(database_url)
    Base.metadata.create_all(first_engine)
    with Session(first_engine) as db:
        admin = set_admin_credentials(db, "Owner@Example.com", "permanent-password")
        db.commit()
        assert admin.password_hash != "permanent-password"
    first_engine.dispose()

    second_engine = create_engine(database_url)
    with Session(second_engine) as db:
        admin = authenticate_admin(db, "owner@example.com", "permanent-password")
        assert admin is not None
        assert admin.email == "owner@example.com"
        assert db.query(AdminUser).count() == 1
    second_engine.dispose()

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.main import app
from app.database import Base, get_db
from app.services.data_service import seed

@pytest.fixture()
def client():
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Testing= sessionmaker(bind=engine,autoflush=False,autocommit=False)
    Base.metadata.create_all(engine)
    def override():
        db=Testing()
        try: yield db
        finally: db.close()
    app.dependency_overrides[get_db]=override
    with Testing() as db: seed(db)
    with TestClient(app) as c: yield c
    app.dependency_overrides.clear(); Base.metadata.drop_all(engine); engine.dispose()

@pytest.fixture()
def user_token(client):
    response=client.post("/auth/token",data={"username":"user@example.test","password":"UserPass!123"})
    return response.json()["access_token"]

@pytest.fixture()
def admin_token(client):
    response=client.post("/auth/token",data={"username":"admin@example.test","password":"AdminPass!123"})
    return response.json()["access_token"]

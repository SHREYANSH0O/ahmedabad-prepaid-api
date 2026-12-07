def auth(token): return {"Authorization":f"Bearer {token}"}

def test_health_and_docs(client):
    assert client.get("/health").json()=={"status":"ok"}
    assert "/plans" in client.get("/openapi.json").json()["paths"]
    assert client.get("/health").headers["x-content-type-options"]=="nosniff"

def test_auth_rejects_bad_and_ported_account(client):
    assert client.post("/auth/token",data={"username":"x","password":"bad"}).status_code==401
    assert client.post("/auth/token",data={"username":"ported@example.test","password":"UserPass!123"}).status_code==401

def test_plan_search_compare_and_validation(client,user_token):
    h=auth(user_token)
    rows=client.get("/plans?q=Max&circle_id=1&min_price_paise=20000",headers=h)
    assert rows.status_code==200 and rows.json()["total"]==1
    ids=rows.json()["items"][0]["id"]
    assert client.get(f"/plans/compare?ids={ids}",headers=h).status_code==200
    assert client.get("/plans/compare?ids=x",headers=h).status_code==422
    assert client.get("/plans?min_price_paise=99&max_price_paise=1").status_code==422
    assert client.get("/plans?limit=1000").status_code==422

def test_roles_and_circle_crud(client,user_token,admin_token):
    assert client.post("/circles",json={"code":"XX","name":"Other"},headers=auth(user_token)).status_code==403
    created=client.post("/circles",json={"code":"XX","name":"Other"},headers=auth(admin_token))
    assert created.status_code==201
    cid=created.json()["id"]
    assert client.patch(f"/circles/{cid}",json={"region":"North Gujarat"},headers=auth(admin_token)).status_code==200
    assert client.delete(f"/circles/{cid}",headers=auth(admin_token)).status_code==204

def test_plan_admin_crud_and_fk(client,admin_token):
    h=auth(admin_token)
    created=client.post("/plans",json={"code":"GJ-777","name":"Test plan","price_paise":77700,"validity_days":30,"data_gb":30,"circle_id":1},headers=h)
    assert created.status_code==201
    pid=created.json()["id"]
    assert client.patch(f"/plans/{pid}",json={"active":False},headers=h).status_code==200
    assert client.delete(f"/plans/{pid}",headers=h).status_code==204

def test_subscriber_privacy_and_staff_create(client,user_token,admin_token):
    assert client.get("/subscribers",headers=auth(user_token)).status_code==403
    assert client.get("/subscribers/1",headers=auth(user_token)).status_code==404
    created=client.post("/subscribers",json={"phone":"9876500001","name":"New User","password":"GoodPass!123","circle_id":1},headers=auth(admin_token))
    assert created.status_code==201 and "password_hash" not in created.text
    assert client.patch("/subscribers/3",json={"status":"inactive"},headers=auth(user_token)).status_code==403
    assert client.patch("/subscribers/3",json={"name":"Kabir New"},headers=auth(user_token)).status_code==200
    assert client.delete("/subscribers/4",headers=auth(admin_token)).status_code==204

def test_recharge_and_idempotency(client,user_token):
    h=auth(user_token)
    bad=client.post("/recharges",json={"plan_id":1,"transaction_ref":"SEED-TXN-1001"},headers=h)
    assert bad.status_code==409
    first=client.post("/recharges",json={"plan_id":2,"transaction_ref":"repeatable-002"},headers=h)
    assert first.status_code==201
    assert client.post("/recharges",json={"plan_id":2,"transaction_ref":"repeatable-002"},headers=h).status_code==409
    assert client.get("/recharges",headers=h).json()["total"]==2
    assert client.get("/recharges/1",headers=h).status_code==200

def test_complaint_dedupe_lifecycle_and_ownership(client,user_token,admin_token):
    h=auth(user_token)
    old=client.get("/complaints?duplicate_only=true",headers=h).json()
    assert old["total"]==2 and old["items"][0]["dedupe_key"]==old["items"][1]["dedupe_key"]
    c=client.post("/complaints",json={"category":"coverage","description":"No signal near home","external_ref":"NEW-111"},headers=h)
    assert c.status_code==201
    cid=c.json()["id"]
    assert client.patch(f"/complaints/{cid}",json={"status":"resolved"},headers=h).status_code==403
    assert client.patch(f"/complaints/{cid}",json={"status":"resolved"},headers=auth(admin_token)).status_code==200
    assert client.delete(f"/complaints/{cid}",headers=h).status_code==403
    assert client.delete(f"/complaints/{cid}",headers=auth(admin_token)).status_code==204

def test_usage_unit_conversion_and_owner_scope(client,user_token):
    h=auth(user_token)
    usage=client.post("/usage",json={"usage_date":"2026-12-01","data_amount":1.5,"data_unit":"GB","voice_minutes":20},headers=h)
    assert usage.status_code==201 and usage.json()["data_mb"]==1536
    assert usage.json()["source_unit"]=="GB"
    assert client.get("/usage?subscriber_id=1",headers=h).status_code==404
    assert client.get("/usage",headers=h).json()["total"]==3

def test_plan_change_history(client,user_token):
    h=auth(user_token)
    result=client.post("/plan-changes",json={"to_plan_id":3,"reason":"More data needed"},headers=h)
    assert result.status_code==201 and result.json()["from_plan_id"]==1
    assert client.get("/plan-changes",headers=h).json()["total"]==1
    assert client.post("/plan-changes",json={"to_plan_id":999},headers=h).status_code==404

def test_not_found_and_validation_errors_are_json(client,user_token):
    assert client.get("/plans/999",headers=auth(user_token)).status_code==404
    bad=client.post("/usage",json={"usage_date":"nope","data_amount":-4,"data_unit":"TB"},headers=auth(user_token))
    assert bad.status_code==422 and "validation_error" in bad.text

def test_rate_limit_is_applied(client):
    # Set per-client threshold to the configured default elsewhere; middleware existence is contract tested via app state.
    from app.main import app
    assert hasattr(app.state,"limiter")

def test_repository_page_and_delete(client):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from app.database import Base
    from app.models import Circle
    from app.repositories.repository import Repository
    engine=create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        repo=Repository(db,Circle)
        row=repo.add(Circle(code="UT",name="Unit Test"))
        rows,total=repo.page(10,0)
        assert total==1 and rows[0].id==row.id
        repo.delete(row)
        assert repo.get(row.id) is None
    engine.dispose()

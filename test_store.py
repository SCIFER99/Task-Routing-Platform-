import pytest
from store import Store, Conflict
from concurrent.futures import ThreadPoolExecutor

@pytest.fixture
def db(tmp_path):
    now=[1000]
    s=Store(tmp_path/"test.db",lambda:now[0]); s.init()
    return s,now

def task(s,t): return s.view(t)[0]

def test_routine(db):
    s,n=db; t=s.create("Review","Finance",scenario="success")
    n[0]+=21; s.tick()
    a=task(s,t)["assignment"]; assert a
    s.resolve(t,a["id"],"accepted")
    assert task(s,t)["state"]=="accepted"
    with pytest.raises(Conflict): s.retry(t,task(s,t)["generation"])

def test_unresolved_restart(db):
    s,n=db; t=s.create("Urgent","Finance","High","unresolved")
    n[0]+=100; s=Store(s.path,lambda:n[0]); s.init(); s.tick()
    assert task(s,t)["waiting"]==100
    assert task(s,t)["state"]=="routing"

def test_late_response(db):
    s,n=db; t=s.create("Review","Finance",scenario="success")
    r=task(s,t); s.manual(t,r["eligible"][0]["id"],r["generation"])
    a=task(s,t)["assignment"]["id"]
    n[0]+=21; s.tick(); s.tick()
    assert task(s,t)["assignment"]["id"]==a
    assert sum("Late response" in e["message"] for e in task(s,t)["events"])==1

@pytest.mark.parametrize("outcome",["declined","failed"])
def test_recover(db,outcome):
    s,n=db; t=s.create("Review","Finance",scenario="success")
    n[0]+=21; s.tick(); a=task(s,t)["assignment"]["id"]
    s.resolve(t,a,outcome,"Unavailable")
    s.retry(t,task(s,t)["generation"],"success")
    n[0]+=21; s.tick()
    assert task(s,t)["assignment"]["id"]!=a
    with pytest.raises(Conflict): s.resolve(t,a,"accepted")

def test_concurrent_manual(db):
    s,n=db; t=s.create("Review","Finance",scenario="success"); r=task(s,t)
    def act(person):
        try: s.manual(t,person,r["generation"]); return True
        except Conflict: return False
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(act,[x["id"] for x in r["eligible"]]))==1

def test_no_match(db):
    s,n=db; t=s.create("Unknown","Other",scenario="success")
    n[0]+=21; s.tick(); assert task(s,t)["state"]=="no_match"

def test_restart_completed_job(db):
    s,n=db; t=s.create("Review","Finance",scenario="success")
    n[0]+=21; s=Store(s.path,lambda:n[0]); s.init(); s.tick()
    assert task(s,t)["state"]=="offered"

def test_multiple_jobs(db):
    s,n=db; ids=[s.create(str(i),"Finance",scenario="success") for i in range(5)]
    n[0]+=21; s.tick()
    assert all(task(s,t)["state"]=="offered" for t in ids)

def test_http(tmp_path):
    from main import create_app
    from fastapi.testclient import TestClient
    with TestClient(create_app(tmp_path/"web.db",worker=False)) as client:
        assert "Assignment operations" in client.get("/").text
        r=client.post("/tasks",data={"title":"HTTP task","area":"Finance","scenario":"unresolved"})
        assert r.status_code==200 and "HTTP task" in r.text
        assert "HTTP task" in client.get("/board").text

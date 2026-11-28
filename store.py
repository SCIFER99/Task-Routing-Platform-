import sqlite3, time, random
from contextlib import contextmanager

AREAS = ("Finance", "Healthcare", "Data analysis", "Operations", "Other")
class Conflict(Exception): pass

class Store:
    def __init__(self, path, clock=time.time):
        self.path, self.clock = path, clock

    @contextmanager
    def tx(self):
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:
            c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def init(self):
        with self.tx() as c:
            for sql in (
                "CREATE TABLE IF NOT EXISTS contributors(id INTEGER PRIMARY KEY, name TEXT NOT NULL)",
                "CREATE TABLE IF NOT EXISTS expertise(contributor INTEGER REFERENCES contributors(id), area TEXT, PRIMARY KEY(contributor,area))",
                "CREATE TABLE IF NOT EXISTS tasks(id INTEGER PRIMARY KEY, title TEXT NOT NULL, area TEXT NOT NULL, priority TEXT NOT NULL, created REAL NOT NULL, state TEXT NOT NULL, generation INTEGER NOT NULL DEFAULT 0)",
                "CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task INTEGER REFERENCES tasks(id), generation INTEGER, started REAL, due REAL, candidate INTEGER REFERENCES contributors(id), returned INTEGER DEFAULT 0, UNIQUE(task,generation))",
                "CREATE TABLE IF NOT EXISTS assignments(id INTEGER PRIMARY KEY, task INTEGER REFERENCES tasks(id), contributor INTEGER REFERENCES contributors(id), state TEXT, source TEXT, created REAL)",
                "CREATE UNIQUE INDEX IF NOT EXISTS one_active ON assignments(task) WHERE state IN ('offered','accepted')",
                "CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, task INTEGER REFERENCES tasks(id), at REAL, actor TEXT, message TEXT)",
                "CREATE TABLE IF NOT EXISTS metadata(key TEXT PRIMARY KEY)"):
                c.execute(sql)
            if c.execute("SELECT 1 FROM metadata WHERE key='seeded'").fetchone(): return
            for name, areas in [("Maya Chen",["Finance","Data analysis"]),("Jordan Ellis",["Healthcare"]),("Sam Rivera",["Operations","Data analysis"]),("Avery Patel",["Finance","Healthcare"])]:
                i=c.execute("INSERT INTO contributors(name) VALUES(?)",(name,)).lastrowid
                c.executemany("INSERT INTO expertise VALUES(?,?)",[(i,a) for a in areas])
            for title,area,priority,scenario in [
                ("Review clinical interview guide","Healthcare","High","normal"),
                ("Validate market sizing","Finance","Normal","success"),
                ("Map research operations","Operations","High","unresolved")]:
                self._create(c,title,area,priority,scenario)
            c.execute("INSERT INTO metadata VALUES('seeded')")

    def event(self,c,t,actor,message):
        c.execute("INSERT INTO events(task,at,actor,message) VALUES(?,?,?,?)",(t,self.clock(),actor,message))

    def task(self,c,t):
        r=c.execute("SELECT * FROM tasks WHERE id=?",(t,)).fetchone()
        if not r: raise Conflict("Task not found")
        return r

    def eligible(self,c,area):
        return c.execute("SELECT contributors.* FROM contributors JOIN expertise ON contributor=id WHERE area=? ORDER BY id",(area,)).fetchall()

    def _route(self,c,t,scenario):
        if scenario not in ("normal","success","unresolved","no_match"): raise Conflict("Invalid scenario")
        r=self.task(c,t)
        if r["state"] not in ("created","routing","declined","failed","no_match"): raise Conflict("Cannot route an active assignment")
        g=r["generation"]+1
        eligible=self.eligible(c,r["area"])
        candidate=random.choice(eligible)["id"] if eligible and scenario!="no_match" else None
        now=self.clock()
        never=scenario=="unresolved" or (scenario=="normal" and random.random()<.2)
        due=None if never else now+random.uniform(5,20)
        if r["state"]=="routing": self.event(c,t,"operator","Previous routing request superseded")
        c.execute("UPDATE tasks SET state='routing',generation=? WHERE id=?",(g,t))
        c.execute("INSERT INTO jobs(task,generation,started,due,candidate) VALUES(?,?,?,?,?)",(t,g,now,due,candidate))
        self.event(c,t,"operator",f"Routing request #{g} submitted; {len(eligible)} eligible contributors")

    def _create(self,c,title,area,priority,scenario):
        title=title.strip()
        if not title or len(title)>200 or area not in AREAS or priority not in ("High","Normal"): raise Conflict("Invalid task details")
        t=c.execute("INSERT INTO tasks(title,area,priority,created,state) VALUES(?,?,?,?,?)",(title,area,priority,self.clock(),"created")).lastrowid
        self.event(c,t,"operator","Task created")
        self._route(c,t,scenario)
        return t

    def create(self,title,area,priority="Normal",scenario="normal"):
        with self.tx() as c: return self._create(c,title,area,priority,scenario)

    def retry(self,t,version,scenario="normal"):
        with self.tx() as c:
            self.check(c,t,version)
            self._route(c,t,scenario)

    def check(self,c,t,version):
        r=self.task(c,t)
        if r["generation"]!=version: raise Conflict("Task changed; refresh and review before retrying")
        return r

    def offer(self,c,t,person,source):
        c.execute("INSERT INTO assignments(task,contributor,state,source,created) VALUES(?,?,?,?,?)",(t,person,"offered",source,self.clock()))
        c.execute("UPDATE tasks SET state='offered',generation=generation+1 WHERE id=?",(t,))
        name=c.execute("SELECT name FROM contributors WHERE id=?",(person,)).fetchone()["name"]
        self.event(c,t,source,f"Assignment offered to {name}")

    def manual(self,t,person,version):
        with self.tx() as c:
            r=self.check(c,t,version)
            if r["state"]=="accepted": raise Conflict("Accepted assignments are final")
            if person not in [x["id"] for x in self.eligible(c,r["area"])]: raise Conflict("Contributor lacks required expertise")
            if r["state"]=="routing": self.event(c,t,"operator","Pending routing superseded by manual action")
            if r["state"]=="offered":
                c.execute("UPDATE assignments SET state='replaced' WHERE task=? AND state='offered'",(t,))
                self.event(c,t,"operator","Previous offer replaced")
            self.offer(c,t,person,"operator")

    def resolve(self,t,assignment,outcome,reason=""):
        if outcome not in ("accepted","declined","failed"): raise Conflict("Invalid response")
        with self.tx() as c:
            self.task(c,t)
            a=c.execute("SELECT * FROM assignments WHERE id=? AND task=? AND state='offered'",(assignment,t)).fetchone()
            if not a: raise Conflict("Offer is no longer active")
            c.execute("UPDATE assignments SET state=? WHERE id=?",(outcome,assignment))
            c.execute("UPDATE tasks SET state=?,generation=generation+1 WHERE id=?",(outcome,t))
            self.event(c,t,"simulation",f"Offer #{assignment} {outcome}"+(f": {reason.strip()[:300]}" if reason.strip() else ""))

    def tick(self):
        with self.tx() as c:
            for j in c.execute("SELECT * FROM jobs WHERE returned=0 AND due<=? ORDER BY due,id",(self.clock(),)).fetchall():
                t=j["task"]; r=self.task(c,t)
                c.execute("UPDATE jobs SET returned=1 WHERE id=?",(j["id"],))
                if r["state"]!="routing" or r["generation"]!=j["generation"]:
                    self.event(c,t,"engine",f"Late response for request #{j['generation']} ignored")
                elif j["candidate"] is None:
                    c.execute("UPDATE tasks SET state='no_match',generation=generation+1 WHERE id=?",(t,))
                    self.event(c,t,"engine","No matching contributor returned")
                else: self.offer(c,t,j["candidate"],"engine")

    def view(self,t=None):
        with self.tx() as c:
            rows=c.execute("SELECT * FROM tasks ORDER BY priority='High' DESC, created DESC").fetchall() if t is None else [self.task(c,t)]
            result=[]
            for row in rows:
                d=dict(row); d["age"]=max(0,int(self.clock()-row["created"]))
                a=c.execute("SELECT a.*,name FROM assignments a JOIN contributors ON contributor=contributors.id WHERE task=? AND state IN ('offered','accepted')",(row["id"],)).fetchone()
                d["assignment"]=dict(a) if a else None
                j=c.execute("SELECT started FROM jobs WHERE task=? AND generation=?",(row["id"],row["generation"])).fetchone()
                d["waiting"]=max(0,int(self.clock()-j["started"])) if j and row["state"]=="routing" else None
                d["eligible"]=[dict(x) for x in self.eligible(c,row["area"])]
                d["events"]=[dict(x) for x in c.execute("SELECT * FROM events WHERE task=? ORDER BY id DESC",(row["id"],))]
                result.append(d)
            return result

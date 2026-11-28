import asyncio, os, logging
from datetime import datetime, timezone
from pathlib import Path
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from store import Store, Conflict, AREAS

def create_app(path=None, worker=True):
    store=Store(path or os.getenv("TERAC_DB","terac.sqlite"))
    templates=Jinja2Templates(directory=str(Path(__file__).parent/"templates"))
    templates.env.filters["utc"]=lambda ts: datetime.fromtimestamp(ts,timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    @asynccontextmanager
    async def lifespan(app):
        store.init()
        async def loop():
            while True:
                try: await asyncio.to_thread(store.tick)
                except Exception: logging.exception("Routing tick failed")
                await asyncio.sleep(.5)
        task=asyncio.create_task(loop()) if worker else None
        try: yield
        finally:
            if task:
                task.cancel()
                await asyncio.gather(task,return_exceptions=True)
    app=FastAPI(lifespan=lifespan)
    app.state.store=store
    def render(request,name,**context):
        return templates.TemplateResponse(request,name,context)
    @app.exception_handler(Conflict)
    async def conflict(request,exc):
        return templates.TemplateResponse(request,"error.html",{"message":str(exc)},status_code=409)
    @app.get("/",response_class=HTMLResponse)
    def home(request:Request):
        return render(request,"index.html",tasks=store.view(),areas=AREAS)
    @app.get("/board",response_class=HTMLResponse)
    def board(request:Request):
        return render(request,"board.html",tasks=store.view())
    @app.get("/tasks/{t}",response_class=HTMLResponse)
    def detail(request:Request,t:int):
        return render(request,"detail.html",task=store.view(t)[0])
    @app.post("/tasks")
    def create(title:str=Form(...),area:str=Form(...),priority:str=Form("Normal"),scenario:str=Form("normal")):
        t=store.create(title,area,priority,scenario)
        return RedirectResponse(f"/tasks/{t}",303)
    @app.post("/tasks/{t}/retry")
    def retry(t:int,version:int=Form(...),scenario:str=Form("normal")):
        store.retry(t,version,scenario)
        return RedirectResponse(f"/tasks/{t}",303)
    @app.post("/tasks/{t}/manual")
    def manual(t:int,person:int=Form(...),version:int=Form(...)):
        store.manual(t,person,version)
        return RedirectResponse(f"/tasks/{t}",303)
    @app.post("/tasks/{t}/resolve")
    def resolve(t:int,assignment:int=Form(...),outcome:str=Form(...),reason:str=Form("")):
        store.resolve(t,assignment,outcome,reason)
        return RedirectResponse(f"/tasks/{t}",303)
    return app

app=create_app()

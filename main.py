import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from contextlib import asynccontextmanager

from routers import web as web_router
from routers import api as api_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Ensure data directory exists
    os.makedirs("data", exist_ok=True)
    # Create database tables
    from database import create_tables
    create_tables()
    yield


app = FastAPI(title="Metricsink", description="Time-series metrics collection and alerting", lifespan=lifespan)

app.include_router(web_router.router)
app.include_router(api_router.router)

app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)

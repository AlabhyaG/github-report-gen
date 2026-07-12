from fastapi import FastAPI
from app.routes import reports


def create_app()-> FastAPI:
    app = FastAPI(title='github_report_gen')
    app.include_router(reports.router)
    return app
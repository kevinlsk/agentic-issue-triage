from fastapi import FastAPI

from issue_triage.api.tickets import router

app = FastAPI()
app.include_router(router)

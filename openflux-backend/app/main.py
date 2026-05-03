from dotenv import load_dotenv
from app.routers import chats, strategies
import os

# Load .env first
load_dotenv()

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import chats
from app.database import create_db_and_tables

app = FastAPI(title="OpenFlux API")

# CORS middleware - allow all origins for development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

app.include_router(chats.router)
app.include_router(strategies.router)

@app.get("/")
def health_check():
    return {"status": "online", "system": "OpenFlux Hybrid Engine"}
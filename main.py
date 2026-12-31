import os
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


from routers.root_router import router as root_router
from routers.agent_router import router as agent_router

load_dotenv()

ENVIRONMENT = os.getenv("ENVIRONMENT", "development")
ORIGINS_STR = os.getenv("ALLOW_ORIGINS", "")
ORIGINS = [origin.strip()
           for origin in ORIGINS_STR.split(",") if origin.strip()]

app = FastAPI(
    title="CineWave Agent API",
    description="CineWave Agent API provides endpoints for chat with the AI agent.",
    version="0.1.0-beta.1",
    contact={
        "name": "Dileepa Bandara",
        "email": "contact@dileepa.dev",
        "url": "https://dileepa.dev"
    },
    license_info={
        "name": "MIT License",
        "url": "https://github.com/dileepadev/cinewave-demo-agent-api/blob/main/LICENSE"
    }
)

print(f"🚀 Starting CineWave Agent API in {ENVIRONMENT} mode...")

# Add CORS middleware to allow requests from the frontend application. Only use this in development.
if ENVIRONMENT == "development":
    app.add_middleware(
        CORSMiddleware,
        allow_origins=ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )


app.include_router(root_router, tags=["Root"])
app.include_router(agent_router, tags=["Agent"])

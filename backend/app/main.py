from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.migrations import upgrade_database
from app.middleware import RateLimitMiddleware, SecurityHeadersMiddleware


@asynccontextmanager
async def lifespan(_: FastAPI):
    upgrade_database()
    yield


def create_app(initialize_schema: bool = True) -> FastAPI:
    app = FastAPI(
        title=get_settings().app_name,
        version="0.2.0",
        lifespan=lifespan if initialize_schema else None,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(
            {
                get_settings().frontend_origin,
                "http://localhost:3000",
                "http://127.0.0.1:3000",
            }
        ),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["Authorization", "Content-Type"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.include_router(router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()

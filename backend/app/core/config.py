"""Core configuration and settings for NAC Backend."""
import os
from pathlib import Path
from typing import List, Set
from pydantic import BaseModel, Field


class Settings(BaseModel):
    PROJECT_NAME: str = "Network Auto-Configurator"
    API_V1_PREFIX: str = "/api"
    VERSION: str = "0.1.0"
    ENVIRONMENT: str = Field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))
    DATABASE_URL: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./nac_database.db")
    )
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "*"
    ]
    # Storage settings for Task 02 File Upload Engine
    STORAGE_DIR: str = Field(
        default_factory=lambda: os.getenv(
            "STORAGE_DIR",
            str(Path(__file__).resolve().parent.parent.parent.parent / "storage" / "uploads")
        )
    )
    MAX_UPLOAD_SIZE_BYTES: int = Field(
        default_factory=lambda: int(os.getenv("MAX_UPLOAD_SIZE_BYTES", str(20 * 1024 * 1024)))  # 20 MB default
    )
    ALLOWED_EXTENSIONS: Set[str] = {"png", "jpg", "jpeg", "unl", "pkt"}

    # Packet Tracer Integration Settings (Task 06)
    PACKET_TRACER_PATH: str = Field(
        default_factory=lambda: os.getenv(
            "PACKET_TRACER_PATH",
            r"D:\cisco packet\Cisco Packet Tracer 9.0.0\bin\PacketTracer.exe"
        )
    )
    PACKET_TRACER_IPC_PORT: int = Field(
        default_factory=lambda: int(os.getenv("PACKET_TRACER_IPC_PORT", "39000"))
    )
    PACKET_TRACER_LAUNCH_TIMEOUT: int = Field(
        default_factory=lambda: int(os.getenv("PACKET_TRACER_LAUNCH_TIMEOUT", "15"))
    )


settings = Settings()

# Ensure storage directory exists on startup
Path(settings.STORAGE_DIR).mkdir(parents=True, exist_ok=True)

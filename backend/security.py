"""Single-operator access control for the shared dashboard."""
import os
import secrets
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

bearer = HTTPBearer(auto_error=False)

def require_operator(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    configured = os.getenv("DASHBOARD_API_KEY", "")
    if len(configured) < 32:
        raise HTTPException(status_code=503, detail="Dashboard access is not configured.")
    candidate = credentials.credentials if credentials else ""
    if not credentials or credentials.scheme.lower() != "bearer" or not secrets.compare_digest(
        candidate.encode("utf-8"), configured.encode("utf-8")
    ):
        raise HTTPException(status_code=401, detail="Valid operator access key required.",
                            headers={"WWW-Authenticate": "Bearer"})

def allowed_origins():
    origins = [x.strip() for x in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173").split(",") if x.strip()]
    if "*" in origins or not origins:
        raise RuntimeError("Configure explicit frontend origins, not wildcard CORS.")
    return origins

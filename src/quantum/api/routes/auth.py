"""Authentication routes for local dashboard session access."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from quantum.api.auth import authenticate_user, create_session_token

router = APIRouter(prefix="/auth", tags=["Authentication"])


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str


@router.post("/login", response_model=LoginResponse)
def login(request: LoginRequest):
    if not authenticate_user(request.username, request.password):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    token = create_session_token(request.username)
    return LoginResponse(access_token=token, username=request.username)


@router.get("/me")
def get_user_profile():
    return {"username": "researcher", "role": "QUANT_RESEARCHER", "access": "FULL_PAPER_TRADING"}

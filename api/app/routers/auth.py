from fastapi import APIRouter, Depends
from pydantic import BaseModel

from ..auth import User, create_token, current_user, find_account, verify_password
from ..errors import ApiError

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/login")
def login(body: LoginIn) -> dict:
    acc = find_account(body.username)
    if not acc or not verify_password(body.password, acc["password_hash"]):
        raise ApiError(401, "AUTH", "Wrong username or password.")
    user = User(**{k: acc.get(k) for k in ("username", "display_name", "role", "technician_id")})
    return {"token": create_token(user), "user": user.model_dump()}


@router.get("/me")
def me(user: User = Depends(current_user)) -> User:
    return user

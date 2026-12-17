from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from app.core.logging import get_logger
from app.db.session import get_db
from app.models import Tenant, User
from app.models.tenant import TenantStatus
from app.schemas import UserCreate, UserResponse, UserUpdate, UserLogin
from app.schemas.users import UserEmailUpdate, UserPasswordUpdate
from app.services import jwtService, getCurrentUser, ensureTenantActive
import bcrypt

router = APIRouter(tags=["Users"])
logger = get_logger(__name__)

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def verify_password(password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), hashed_password.encode())
    except ValueError:  # bcrypt raises for passwords longer than 72 bytes
        return False

# Checked when the user does not exist, so that login takes the same time either way.
DUMMY_PASSWORD_HASH = hash_password("no such user")


@router.post("/login", response_model=UserResponse)
async def login(loginModel: UserLogin, db: AsyncSession = Depends(get_db)):
    if loginModel.email:
        stmt = select(User).where(User.email == loginModel.email)
    else:
        # username is only unique within a tenant, so it needs the tenant to pick one user.
        if not loginModel.tenant_slug:
            raise HTTPException(status_code=400, detail="tenant_slug is required when logging in with username")
        stmt = (
            select(User)
            .join(Tenant, Tenant.id == User.tenant_id)
            .where(User.username == loginModel.username, Tenant.slug == loginModel.tenant_slug)
        )
    exist_user = (await db.execute(stmt)).scalars().first()
    password_ok = verify_password(
        loginModel.password, exist_user.hashed_password if exist_user else DUMMY_PASSWORD_HASH
    )
    if not exist_user or not password_ok:
        raise HTTPException(status_code=401, detail="Wrong username/email or password")
    if not exist_user.is_enabled:
        raise HTTPException(status_code=401, detail="Account is disabled")
    await ensureTenantActive(db, exist_user.tenant_id)
    token = jwtService.createUserToken(exist_user)
    pydantic_user = UserResponse.model_validate(exist_user)
    pydantic_user.token = token
    return pydantic_user

@router.post("/register", response_model=UserResponse)
async def register(user: UserCreate, db: AsyncSession = Depends(get_db)):
    try:
        stmt = select(User).where(User.email == user.email)
        existing_user = (await db.execute(stmt)).scalars().first()
        if existing_user:
            raise HTTPException(status_code=400, detail="Email already registered")
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        # The exception text holds the SQL and its parameters, so it only goes to the log.
        logger.exception("register_failed")
        raise HTTPException(status_code=500, detail="Internal server error") from exc

    tenant_stmt = select(Tenant).where(
        Tenant.slug == user.tenant_slug,
        Tenant.status == TenantStatus.ACTIVE,
        Tenant.deleted_at.is_(None),
    )
    tenant = (await db.execute(tenant_stmt)).scalars().first()
    if not tenant:
        raise HTTPException(status_code=400, detail="Unknown or inactive tenant")

    username_stmt = select(User.id).where(User.tenant_id == tenant.id, User.username == user.username)
    if (await db.execute(username_stmt)).first():
        raise HTTPException(status_code=400, detail="Username already taken in this tenant")

    hashed_pw = hash_password(user.password)
    db_user = User(
        tenant_id=tenant.id,
        email=user.email,
        username=user.username,
        first_name=user.first_name,
        last_name=user.last_name,
        hashed_password=hashed_pw
    )
    db.add(db_user)
    try:
        await db.commit()
    except IntegrityError as exc:
        # The pre-checks above race with concurrent registrations; the unique
        # constraints on email and (tenant_id, username) are the real guard.
        await db.rollback()
        raise HTTPException(status_code=400, detail="Email or username already registered") from exc
    await db.refresh(db_user)

    token = jwtService.createUserToken(db_user)
    user_pydantic = UserResponse.model_validate(db_user)
    user_pydantic.token = token
    return user_pydantic

@router.get("/")
async def getInfo(currUser: UserResponse = Depends(getCurrentUser)):
    return {"message": "Hello from HK AI Backend"}


def ensure_self(user_id: UUID, currUser: User) -> None:
    # Account changes are self-service only; without this any logged-in user could
    # rewrite another user's (or another tenant's) email/password by sending their id.
    if user_id != currUser.id:
        raise HTTPException(status_code=403, detail="Not allowed to modify another user")


def ensure_current_password(current_password: str, user: User) -> None:
    # 403, not 401: the token is fine, so clients must not treat this as a lost session.
    if not verify_password(current_password, user.hashed_password):
        raise HTTPException(status_code=403, detail="Current password is incorrect")


@router.get("/user/{user_id}", response_model=UserResponse)
async def get_user(user_id: UUID, db: AsyncSession = Depends(get_db), currUser: User = Depends(getCurrentUser)):
    stmt = select(User).where(User.id == user_id, User.tenant_id == currUser.tenant_id)
    user = (await db.execute(stmt)).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    return user


@router.get("/users", response_model=list[UserResponse])
async def get_users(db: AsyncSession = Depends(get_db), currUser: User = Depends(getCurrentUser)):
    users = (await db.execute(select(User).where(User.tenant_id == currUser.tenant_id))).scalars().all()
    return users


@router.post("/update", response_model=UserResponse)
async def update_user(user: UserUpdate, db: AsyncSession = Depends(get_db), currUser: User = Depends(getCurrentUser)):
    ensure_self(user.id, currUser)
    exist_user = (await db.execute(select(User).filter(User.id == user.id))).scalars().first()
    if not exist_user:
        raise HTTPException(status_code=404, detail="User not found")
    changes = user.model_dump(exclude_unset=True, exclude={"id"})
    if "username" in changes:
        username_stmt = select(User.id).where(
            User.tenant_id == exist_user.tenant_id, User.username == user.username, User.id != exist_user.id
        )
        if (await db.execute(username_stmt)).first():
            raise HTTPException(status_code=400, detail="Username already taken in this tenant")
    for field, value in changes.items():
        setattr(exist_user, field, value)
    await db.commit()
    return exist_user

@router.post("/email", response_model=UserResponse)
async def change_email(user: UserEmailUpdate, db: AsyncSession = Depends(get_db), currUser: User = Depends(getCurrentUser)):
    ensure_self(user.id, currUser)
    exist_user = (await db.execute(select(User).where(User.id == user.id))).scalars().first()
    if not exist_user:
        raise HTTPException(status_code=404, detail="User not found")
    ensure_current_password(user.current_password, exist_user)
    check_email = (await db.execute(select(User).where(User.id != user.id, User.email == user.email))).scalars().first()
    if check_email:
        raise HTTPException(status_code=500, detail="Used email")
    exist_user.email = user.email
    await db.commit()
    return exist_user


@router.post("/password", response_model=UserResponse)
async def change_password(user: UserPasswordUpdate, db: AsyncSession = Depends(get_db), currUser: User = Depends(getCurrentUser)):
    ensure_self(user.id, currUser)
    # Locked and re-read: two concurrent changes must not both write the same version, or
    # a token issued between them would survive the second one.
    stmt = (
        select(User).where(User.id == user.id)
        .with_for_update().execution_options(populate_existing=True)
    )
    exist_user = (await db.execute(stmt)).scalars().first()
    if not exist_user:
        raise HTTPException(status_code=404, detail="User not found")
    ensure_current_password(user.current_password, exist_user)
    hashed_pw = hash_password(user.password)
    exist_user.hashed_password = hashed_pw
    exist_user.token_version += 1
    await db.commit()
    return exist_user

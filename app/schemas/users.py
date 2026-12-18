from uuid import UUID

from pydantic import BaseModel, EmailStr, field_validator, model_validator
from typing import Optional
from datetime import datetime

# a complete set of DTOs 

class UserBase(BaseModel):
    email: EmailStr
    username: str
    first_name: Optional[str] = None # can be none
    last_name: Optional[str] = None # can be none
    

# Model for creating a new user (request body)
class UserCreate(UserBase):
    password: str
    tenant_slug: str  # tenant must already exist and be ACTIVE

# Model for updating user info (request body). Omitted fields stay unchanged.
class UserUpdate(BaseModel):
    id: UUID
    username: Optional[str] = None
    first_name: Optional[str] = None # can be none
    last_name: Optional[str] = None # can be none

    @field_validator("username")
    @classmethod
    def username_is_not_null(cls, value: Optional[str]) -> str:
        # Not run when username is omitted, only when it is sent as null.
        if value is None:
            raise ValueError("username cannot be null")
        return value

# Changing a credential needs the current password, so a stolen token alone is not
# enough to take the account over.
class UserEmailUpdate(BaseModel):
    id: UUID
    email: EmailStr
    current_password: str

class UserPasswordUpdate(BaseModel):
    id: UUID
    password: str  # the new password
    current_password: str

# Model for user login (request body)
class UserLogin(BaseModel):
    email: Optional[EmailStr] = None
    username: Optional[str] = None
    tenant_slug: Optional[str] = None  # required with username, which is only unique per tenant
    password: str

    @model_validator(mode="after")
    def has_an_identity(self):
        if not self.email and not self.username:
            raise ValueError("email or username is required")
        return self

# Model for user response (API response)
class UserResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    email: EmailStr
    username: str
    is_active: bool
    token: Optional[str] = None
    class Config:
        from_attributes = True  # Allows conversion from SQLAlchemy models


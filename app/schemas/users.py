from uuid import UUID

from pydantic import BaseModel, EmailStr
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

# Model for updating user info (request body)
class UserUpdate(BaseModel):
    id: UUID
    username: Optional[str] = None
    first_name: Optional[str] = None # can be none
    last_name: Optional[str] = None # can be none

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


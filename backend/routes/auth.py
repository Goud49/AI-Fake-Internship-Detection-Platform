from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from jose import JWTError, jwt
import bcrypt
from datetime import datetime, timedelta
from bson import ObjectId
import uuid

from config import get_settings
from database.mongodb import get_db
from schemas.user import UserRegister, UserResponse, TokenResponse

router   = APIRouter()
oauth2   = OAuth2PasswordBearer(tokenUrl="/api/auth/login")
settings = get_settings()

# In-memory user store for development when MongoDB is unavailable
_in_memory_users = {}

# --- Helpers ---
def hash_password(password: str) -> str:
    pwd_bytes = password.encode('utf-8')
    salt = bcrypt.gensalt()
    hashed_pwd = bcrypt.hashpw(pwd_bytes, salt)
    return hashed_pwd.decode('utf-8')

def verify_password(plain: str, hashed: str) -> bool:
    plain_bytes = plain.encode('utf-8')
    hashed_bytes = hashed.encode('utf-8')
    return bcrypt.checkpw(plain_bytes, hashed_bytes)

def create_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)

async def get_current_user(token: str = Depends(oauth2)):
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        
        db = get_db()
        if db is None:
            # Use in-memory store for development
            user = _in_memory_users.get(user_id)
            if not user:
                raise HTTPException(status_code=401, detail="User not found")
            return user
        
        user = await db["users"].find_one({"_id": ObjectId(user_id)})
        if not user:
            raise HTTPException(status_code=401, detail="User not found")
        return user
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")

# --- Routes ---
@router.post("/register", response_model=TokenResponse)
async def register(data: UserRegister):
    db = get_db()
    
    if db is None:
        # Use in-memory store for development
        for uid, user in _in_memory_users.items():
            if user.get("email") == data.email:
                raise HTTPException(status_code=400, detail="Email already registered")
        
        user_id = str(uuid.uuid4())
        user_doc = {
            "id":        user_id,
            "_id":       user_id,
            "name":      data.name,
            "email":     data.email,
            "password":  hash_password(data.password),
            "created_at": datetime.utcnow()
        }
        _in_memory_users[user_id] = user_doc
        token = create_token({"sub": user_id})
        return TokenResponse(access_token=token)

    existing = await db["users"].find_one({"email": data.email})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")

    user_doc = {
        "name":       data.name,
        "email":      data.email,
        "password":   hash_password(data.password),
        "created_at": datetime.utcnow()
    }
    result  = await db["users"].insert_one(user_doc)
    token   = create_token({"sub": str(result.inserted_id)})
    return TokenResponse(access_token=token)

@router.post("/login", response_model=TokenResponse)
async def login(form: OAuth2PasswordRequestForm = Depends()):
    db = get_db()
    
    if db is None:
        # Use in-memory store for development
        user = None
        for uid, u in _in_memory_users.items():
            if u.get("email") == form.username:
                user = u
                break
        
        if not user or not verify_password(form.password, user["password"]):
            raise HTTPException(status_code=401, detail="Invalid email or password")
        
        token = create_token({"sub": user["_id"]})
        return TokenResponse(access_token=token)
    
    user = await db["users"].find_one({"email": form.username})

    if not user or not verify_password(form.password, user["password"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_token({"sub": str(user["_id"])})
    return TokenResponse(access_token=token)

@router.get("/me", response_model=UserResponse)
async def get_me(current_user: dict = Depends(get_current_user)):
    user_id = current_user.get("_id") or current_user.get("id")
    if hasattr(user_id, '__str__'):
        user_id = str(user_id)
    return UserResponse(
        id         = user_id,
        name       = current_user["name"],
        email      = current_user["email"],
        created_at = current_user["created_at"]
    )
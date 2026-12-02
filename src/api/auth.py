# src/api/auth.py
from src.core.security import create_access_token, get_password_hash, verify_password
from src.db.database import get_db
from fastapi import APIRouter, Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from src.core.config import settings
from src.models.domain import UserDB
from src.models.schemas import AuthToken, LoginRequest, RegisterRequest, User
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])
bearer = HTTPBearer()

def user_from_token(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key, algorithms=["HS256"])
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Token invalid")
    user = db.query(UserDB).filter(UserDB.id == user_id).first()
    if user is None:
        raise HTTPException(status_code=401, detail="Utilizatorul nu există")
    return user

def admin_user(user: UserDB = Depends(user_from_token)):
    if user.rol != "ADMINISTRATOR":
        raise HTTPException(status_code=403, detail="Este necesar rolul de administrator")
    return user

def serialize_user(db_user: UserDB) -> User:
    return User(id=db_user.id, name=db_user.nume, email=db_user.email, role=db_user.rol)


@router.post("/register", response_model=User, status_code=201)
def register(user_req: RegisterRequest, db: Session = Depends(get_db)):
    # Verificăm dacă adresa de email există deja
    db_user = db.query(UserDB).filter(UserDB.email == user_req.email).first()
    if db_user:
        raise HTTPException(
            status_code=409, detail="Există deja un cont cu acest e-mail"
        )

    # Creăm utilizatorul nou cu parola criptată
    nou_utilizator = UserDB(
        nume=user_req.name,
        email=user_req.email,
        parola_hash=get_password_hash(user_req.password),
        rol="STUDENT",  # Punem student implicit pentru noile conturi
    )
    db.add(nou_utilizator)
    db.commit()
    db.refresh(nou_utilizator)

    return serialize_user(nou_utilizator)


@router.post("/login", response_model=AuthToken)
def login(login_req: LoginRequest, db: Session = Depends(get_db)):
    # Căutăm utilizatorul în baza de date
    db_user = db.query(UserDB).filter(UserDB.email == login_req.email).first()

    # Verificăm dacă există utilizatorul și parola corespunde
    if not db_user or not verify_password(login_req.password, db_user.parola_hash):
        raise HTTPException(status_code=401, detail="Email sau parolă incorectă")

    # Generăm token-ul
    token = create_access_token(data={"sub": str(db_user.id), "role": db_user.rol})
    return AuthToken(accessToken=token, expiresIn=7200)

@router.get("/me", response_model=User)
def me(user: UserDB = Depends(user_from_token)):
    return serialize_user(user)

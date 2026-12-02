# src/api/auth.py
from src.core.security import create_access_token, get_password_hash, verify_password
from src.db.database import get_db
from fastapi import APIRouter, Depends, HTTPException, status
from src.models.domain import UserDB
from src.models.schemas import AuthToken, LoginRequest, RegisterRequest, User
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1/auth", tags=["Auth"])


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

    return User(
        id=nou_utilizator.id,
        name=nou_utilizator.nume,
        email=nou_utilizator.email,
        role=nou_utilizator.rol,
    )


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

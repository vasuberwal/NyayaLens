"""Signed short-lived bearer tokens and scrypt password hashes (no client role headers)."""
from __future__ import annotations
import base64, hashlib, hmac, json, os, secrets, time
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session
from .db import get_db
from .models import User

_DEV_SECRET="nyayalens-local-development-secret-key-rotate-before-deployment"
def _secret():
    secret=os.getenv("NYAYALENS_JWT_SECRET",_DEV_SECRET)
    if len(secret)<32: raise RuntimeError("NYAYALENS_JWT_SECRET must be at least 32 characters")
    return secret.encode()
def hash_password(password:str)->str:
    if len(password)<12: raise ValueError("Password must be at least 12 characters")
    salt=secrets.token_bytes(16); out=hashlib.scrypt(password.encode(),salt=salt,n=2**14,r=8,p=1)
    return "scrypt$16384$8$1$"+base64.urlsafe_b64encode(salt).decode()+"$"+base64.urlsafe_b64encode(out).decode()
def verify_password(password:str,stored:str)->bool:
    try:
        scheme,n,r,p,salt,digest=stored.split("$"); salt=base64.urlsafe_b64decode(salt); expected=base64.urlsafe_b64decode(digest)
        actual=hashlib.scrypt(password.encode(),salt=salt,n=int(n),r=int(r),p=int(p),dklen=len(expected))
        return scheme=="scrypt" and hmac.compare_digest(actual,expected)
    except Exception: return False
def _b64(b:bytes)->str:return base64.urlsafe_b64encode(b).rstrip(b"=").decode()
def issue_token(user:User)->str:
    head=_b64(b'{"alg":"HS256","typ":"JWT"}')
    body=_b64(json.dumps({"sub":user.id,"role":user.role,"exp":int(time.time())+1800},separators=(",",":")).encode())
    raw=f"{head}.{body}"; sig=_b64(hmac.new(_secret(),raw.encode(),hashlib.sha256).digest())
    return f"{raw}.{sig}"
def verify_token(token:str):
    try:
        head,body,sig=token.split("."); raw=f"{head}.{body}"
        exp_sig=_b64(hmac.new(_secret(),raw.encode(),hashlib.sha256).digest())
        if not hmac.compare_digest(sig,exp_sig): raise ValueError()
        data=json.loads(base64.urlsafe_b64decode(body+"="*((4-len(body)%4)%4)))
        if data["exp"]<time.time(): raise ValueError()
        return data
    except Exception: raise HTTPException(401,"Invalid or expired bearer token")
def actor(authorization:str|None=Header(default=None),db:Session=Depends(get_db)):
    if not authorization or not authorization.lower().startswith("bearer "): raise HTTPException(401,"Bearer authentication required")
    claims=verify_token(authorization.split(None,1)[1]); user=db.get(User,claims["sub"])
    if not user or not user.active: raise HTTPException(401,"Account is unavailable")
    return user
def require(*roles):
    def dep(user:User=Depends(actor)):
        if user.role not in roles: raise HTTPException(403,"Insufficient role")
        return user
    return dep

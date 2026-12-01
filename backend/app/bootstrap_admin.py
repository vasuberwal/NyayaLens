"""Create the first administrator from environment settings; safe to rerun."""
import os
from sqlalchemy import select
from .db import SessionLocal
from .models import User
from .auth import hash_password

def main():
 email=os.getenv('BOOTSTRAP_ADMIN_EMAIL','').strip().lower();password=os.getenv('BOOTSTRAP_ADMIN_PASSWORD','')
 if not email or not password:raise SystemExit('Set BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD in .env first.')
 with SessionLocal() as db:
  user=db.scalar(select(User).where(User.email==email))
  if user:print('Bootstrap administrator already exists; no changes made.');return
  user=User(id=__import__('uuid').uuid4().hex,email=email,display_name='NyayaLens Administrator',role='admin',password_hash=hash_password(password))
  db.add(user);db.commit();print('Bootstrap administrator created. Sign in through /api/v1/auth/login.')
if __name__=='__main__':main()

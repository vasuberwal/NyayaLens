import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from backend.app.db import Base,get_db
from backend.app.main import app
from backend.app.models import User,CollectionSlot
from backend.app.auth import hash_password,issue_token

@pytest.fixture(scope='session')
def client():
 engine=create_engine('sqlite://',connect_args={'check_same_thread':False},poolclass=StaticPool)
 Base.metadata.create_all(engine);Session=sessionmaker(bind=engine,expire_on_commit=False)
 def override():
  db=Session()
  try:yield db
  finally:db.close()
 app.dependency_overrides[get_db]=override
 with Session() as db:
  for i in range(1,301):db.add(CollectionSlot(id=f'slot-{i}',slot_number=i))
  for key,role in [('admin','admin'),('ann1','annotator'),('ann2','annotator'),('researcher','researcher')]:
   db.add(User(id=key,email=key+'@test.local',display_name=key,role=role,password_hash=hash_password('test-password-long-'+key)))
  db.commit()
 with TestClient(app) as c:yield c
 app.dependency_overrides.clear();Base.metadata.drop_all(engine);engine.dispose()

@pytest.fixture
def tokens(client):
 from backend.app.db import SessionLocal
 # Authenticate via the real endpoint, not role headers.
 out={}
 for role,user in [('admin','admin'),('annotator','ann1'),('annotator2','ann2'),('researcher','researcher')]:
  r=client.post('/api/v1/auth/login',json={'email':user+'@test.local','password':'test-password-long-'+user})
  assert r.status_code==200
  out[role]=r.json()['access_token']
 return out

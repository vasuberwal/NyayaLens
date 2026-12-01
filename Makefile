.PHONY: up down api web test smoke
up:
	docker compose up --build
down:
	docker compose down
api:
	cd backend && uvicorn app.main:app --reload --port 8000
web:
	cd frontend && npm run dev
test:
	cd backend && python -m pytest ../tests -q
smoke:
	python -m ml.train --smoke-test

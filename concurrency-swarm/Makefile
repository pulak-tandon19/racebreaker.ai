.PHONY: help install test service swarm dashboard docker-up docker-down k8s-deploy clean

VENV_PYTHON = .venv/Scripts/python.exe
VENV_PYTEST = .venv/Scripts/pytest.exe
VENV_STREAMLIT = .venv/Scripts/streamlit.exe
VENV_UVICORN = .venv/Scripts/uvicorn.exe

help:
	@echo "Cloud-Native Concurrency Swarm & Race-Condition Hunter"
	@echo "======================================================="
	@echo "  make install     - Install all project dependencies"
	@echo "  make test        - Run test suite"
	@echo "  make service     - Run vulnerable FastAPI target microservice"
	@echo "  make swarm       - Run autonomous multi-agent race condition hunter"
	@echo "  make dashboard   - Launch Streamlit observability dashboard"
	@echo "  make docker-up   - Start PostgreSQL and Redis via Docker Compose"
	@echo "  make docker-down - Stop Docker Compose containers"
	@echo "  make k8s-deploy  - Apply Kubernetes manifests"
	@echo "  make clean       - Remove cached artifacts"

install:
	$(VENV_PYTHON) -m pip install -e ".[dev]"

test:
	$(VENV_PYTEST) -v

service:
	$(VENV_UVICORN) target_service.app.main:app --host 0.0.0.0 --port 8000 --reload

swarm:
	$(VENV_PYTHON) -m agents.runner

dashboard:
	$(VENV_STREAMLIT) run dashboard/app.py

docker-up:
	docker compose -f docker-compose.dev.yml up -d

docker-down:
	docker compose -f docker-compose.dev.yml down -v

k8s-deploy:
	kubectl apply -f k8s/infra/
	kubectl apply -f k8s/target/
	kubectl apply -f k8s/chaos/

clean:
	rm -rf .pytest_cache build dist *.egg-info

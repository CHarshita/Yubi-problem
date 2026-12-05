export PYTHONPATH := src

.PHONY: run test bench serve
run:
	uv run --locked python -m voiceaudit.demo
test:
	uv run --locked pytest -q
bench:
	uv run --locked python -m voiceaudit.benchmark
serve:
	uv run --locked uvicorn voiceaudit.api:create_app --factory --host 127.0.0.1

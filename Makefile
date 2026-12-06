.PHONY: test lint
test:
	cd backend && pytest
lint:
	cd backend && ruff check .

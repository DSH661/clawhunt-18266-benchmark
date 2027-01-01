# Convenience targets (make is NOT installed on the authoring host; these were not executed locally).
up:
	docker compose up -d --build

seed:
	python manage.py migrate --noinput
	python scripts/seed.py

test:
	python manage.py test tests.legacy -v 1

down:
	docker compose down -v

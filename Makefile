.PHONY: up down logs migrate shell healthz ps test

# Démarrer la stack complète en arrière-plan (rebuild si nécessaire)
up:
	docker compose up --build -d

# Arrêter et supprimer les volumes (données Postgres incluses)
down:
	docker compose down -v

# Suivre les logs en temps réel
logs:
	docker compose logs -f

# Appliquer les migrations manuellement (hors cycle compose up)
migrate:
	docker compose run --rm migrate

# Ouvrir un shell dans le container api
shell:
	docker compose exec api bash

# Vérifier la liveness de l'API
healthz:
	curl -s http://localhost:8000/healthz | python3 -m json.tool

# Afficher l'état des services
ps:
	docker compose ps

# Lancer la suite de tests
test:
	uv run pytest -q

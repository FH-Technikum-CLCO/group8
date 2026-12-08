"""App Service entry point: Terraform's startup command runs `gunicorn ... app:app`."""

from chargers_api import create_app

app = create_app()

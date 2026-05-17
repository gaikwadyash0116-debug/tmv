""""
ASGI entry point that uvicorn (supervisor) starts as `server:app`.
Exposes the Django ASGI application so the supervisor-managed uvicorn
process serves the Django "Career Match Hub" portal on port 8001.
"""
import os
import django
from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

app = get_asgi_application()

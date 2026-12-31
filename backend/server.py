"""The entry point for Vercel, which needs a ready-made variable called "app".

Local development does not use this file: Uvicorn calls create_app itself.
"""

from app.main import create_app

app = create_app()

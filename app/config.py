import os

DATA_DIR = os.getenv("DATA_DIR", "./data")

# Größte erlaubte Datei in der Dokumentenablage
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "25"))

# Anmeldung über app-portal. PORTAL_URL: Adresse, unter der diese App das Portal erreicht (im Cluster der Service).
PORTAL_URL = os.getenv("PORTAL_URL", "http://localhost:8097").rstrip("/")
# Adresse des Portals im Browser, für den Link „Zum Portal“. "/" = Portal liegt auf derselben Domain an der Wurzel.
PORTAL_PUBLIC_URL = os.getenv("PORTAL_PUBLIC_URL", "/")
PORTAL_TIMEOUT = float(os.getenv("PORTAL_TIMEOUT", "5"))

# Langfuse-Tracing (optional; aktiv, sobald Public und Secret Key gesetzt sind)
LANGFUSE_PUBLIC_KEY = os.getenv("LANGFUSE_PUBLIC_KEY", "")
LANGFUSE_SECRET_KEY = os.getenv("LANGFUSE_SECRET_KEY", "")
LANGFUSE_BASE_URL = os.getenv("LANGFUSE_BASE_URL", os.getenv("LANGFUSE_HOST", "http://localhost:3000"))
LANGFUSE_ENVIRONMENT = os.getenv("LANGFUSE_ENVIRONMENT", "default")
# true: auch die Werte der Geschäftspartner gehen an Langfuse. Standard ist false, weil es Kontaktdaten sein können.
LANGFUSE_LOG_CONTENT = os.getenv("LANGFUSE_LOG_CONTENT", "false").lower() == "true"
TRACING_ENABLED = bool(LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY)

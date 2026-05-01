"""
Django settings for Fuel Route Planner.
"""
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

# ── Security ─────────────────────────────────────────────────────────────────
SECRET_KEY = os.getenv("SECRET_KEY", "django-insecure-dev-only-change-in-production")
DEBUG = os.getenv("DEBUG", "True") == "True"
ALLOWED_HOSTS = ["*"]

# ── Apps ──────────────────────────────────────────────────────────────────────
INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "route_planner",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "fuel_route.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": []},
    },
]

WSGI_APPLICATION = "fuel_route.wsgi.application"

# No database needed - fuel data is file-based
DATABASES = {}

# ── REST Framework ────────────────────────────────────────────────────────────
REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES":   ["rest_framework.parsers.JSONParser"],
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "UNAUTHENTICATED_USER": None,
}

STATIC_URL = "/static/"

# ── App-specific settings ─────────────────────────────────────────────────────
ORS_API_KEY = os.getenv("ORS_API_KEY", "")

FUEL_DATA_PATH = os.getenv(
    "FUEL_DATA_PATH",
    str(BASE_DIR / "data" / "fuel_prices.csv"),
)

# Vehicle constraints
VEHICLE_MAX_RANGE_MILES        = 500
VEHICLE_MPG                    = 10
VEHICLE_TANK_GALLONS           = VEHICLE_MAX_RANGE_MILES / VEHICLE_MPG  # 50

# How far off-route (miles) a fuel station may be
FUEL_STATION_SEARCH_RADIUS_MILES = 50

import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

# Límites explícitos ISO/IEC 27001:2022 (Controles A.8.5, A.8.9, A.8.28)
LIMITE_INACTIVIDAD_SESION_SEGUNDOS: int = 1800  # 30 minutos (A.8.5)
TIMEOUT_CONEXION_DB_SEGUNDOS: int = 5           # Máx. 5s (A.8.9 / A.8.28)
MIN_LONGITUD_PASSWORD: int = 12                 # Política corporativa (A.8.24)

def obtener_variable_entorno(nombre: str) -> str:
    """Valida variables críticas al arranque aplicando patrón Fail-Fast (A.8.9)."""
    valor = os.environ.get(nombre)
    if not valor:
        raise ImproperlyConfigured(f"Falta variable de entorno obligatoria: {nombre}")
    return valor

SECRET_KEY = obtener_variable_entorno('DJANGO_SECRET_KEY')
DEBUG = os.environ.get('DJANGO_DEBUG', 'False').lower() == 'true'
ALLOWED_HOSTS = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.mysql',
        'NAME': obtener_variable_entorno('DB_NAME'),
        'USER': obtener_variable_entorno('DB_USER'),
        'PASSWORD': obtener_variable_entorno('DB_PASSWORD'),
        'HOST': os.environ.get('DB_HOST', '127.0.0.1'),
        'PORT': os.environ.get('DB_PORT', '3306'),
        'OPTIONS': {
            'init_command': "SET sql_mode='STRICT_TRANS_TABLES'",
            'charset': 'utf8mb4',
            'connect_timeout': TIMEOUT_CONEXION_DB_SEGUNDOS,
        }
    }
}

# Control A.8.24: Hashing robusto con Bcrypt / Argon2 (elimina MD5)
PASSWORD_HASHERS = [
    'django.contrib.auth.hashers.BCryptSHA256PasswordHasher',
    'django.contrib.auth.hashers.Argon2PasswordHasher',
]

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
     'OPTIONS': {'min_length': MIN_LONGITUD_PASSWORD}},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# Controles A.8.5 y A.8.20: Cookies seguras y CORS restringido
SESSION_COOKIE_AGE = LIMITE_INACTIVIDAD_SESION_SEGUNDOS
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_SECURE = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = 'Strict'
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_HTTPONLY = True

CORS_ALLOW_ALL_ORIGINS = False
CORS_ALLOWED_ORIGINS = os.environ.get('CORS_ALLOWED_ORIGINS', 'https://reservas.tuchile.cl').split(',')
PAYMENT_GATEWAY_API_KEY = obtener_variable_entorno('PAYMENT_GATEWAY_API_KEY')

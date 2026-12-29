"""Settings partilhados por todos os ambientes · settings shared by every environment.

PT: tudo o que é igual em dev, test e prod vive aqui; o que muda vem do ambiente
(`.env`, nunca no git). EN: everything identical across dev, test and prod lives
here; whatever differs comes from the environment (`.env`, never in git).
"""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(DEBUG=(bool, False))
environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY")  # sem default: sem SECRET_KEY a app não arranca
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=[])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # apps do projeto · project apps
    "accounts",
    "core",
    "shop",
    "deliveries",  # M1 · recurso do Diogo
    "reviews",  # M1 · recurso do Filipe
    "testdrives",  # M1 · recurso do Rúben
    # bibliotecas · third-party
    "corsheaders",  # Ficha 03 · Parte 3: CORS
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "rest_framework_simplejwt.token_blacklist",  # Ficha 03 · Parte 1: blacklist
]

REST_FRAMEWORK = {
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    # Ficha 03 · Parte 1: JWT primeiro (pedido sem credenciais → 401, não 403)
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    # Ficha 03 · Parte 1: tudo fechado por omissão; abre-se endpoint a endpoint
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # M1: todos os erros com a forma da RFC 9457 (application/problem+json)
    "EXCEPTION_HANDLER": "core.exceptions.problem_details_handler",
    # Ficha 03 · Parte 3: limites por "scope" (usados com ScopedRateThrottle)
    "DEFAULT_THROTTLE_RATES": {
        "auth": "10/minute",  # login: 10 tentativas por minuto por IP
    },
}

SPECTACULAR_SETTINGS = {
    "TITLE": "DriveNow API",
    "VERSION": "3.0.0",  # M2: a SPA gera os tipos a partir deste schema; M3: recibo e exportação
    # M2: um componente para o pedido (…Request) e outro para a resposta, para o
    # openapi-typescript saber que id, status, total… só existem na resposta.
    "COMPONENT_SPLIT_REQUEST": True,
    # M3: o estado da encomenda também é um campo do pedido de exportação; o nome fica fixo.
    "ENUM_NAME_OVERRIDES": {"OrderStatusEnum": "shop.models.Order.Status"},
}

MIDDLEWARE = [
    # Ficha 03 · Parte 3: TEM de ser o primeiro — o preflight OPTIONS não traz token
    # e não pode ser bloqueado por outro middleware antes de receber os cabeçalhos CORS.
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Ficha 06: no fim, para medir tudo o que acontece dentro da vista (queries incluídas).
    "core.middleware.RequestLogMiddleware",
]

# Ficha 03 · Parte 3: só estas origens podem ler respostas da API num browser.
# Uma lista por ambiente, vinda do .env; nunca CORS_ALLOW_ALL_ORIGINS fora de dev.
CORS_ALLOWED_ORIGINS = env.list("CORS_ALLOWED_ORIGINS", default=["http://localhost:5173"])
CORS_URLS_REGEX = r"^/api/.*$"  # só a API; o /admin/ fica de fora

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASES = {"default": env.db("DATABASE_URL")}

# Modelo de utilizador próprio desde o primeiro dia · custom user model from day one
AUTH_USER_MODEL = "accounts.User"

# Ficha 03 · Parte 3: Argon2 para passwords novas; PBKDF2 continua a validar as antigas
# (e o Django converte-as para Argon2 no próximo login).
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},  # Ficha 03 · Parte 3 (era 8)
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# M3: as mensagens do Django e do DRF em português (as nossas já estavam).
LANGUAGE_CODE = "pt-pt"
TIME_ZONE = "Europe/Lisbon"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# M2 (extra): o remetente dos emails ao cliente sobre as entregas (deliveries/notifications.py).
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="DriveNow <entregas@drivenow.example>")

# M3: o Redis tem dois papéis, em bases separadas para um FLUSHDB da cache não apagar a fila.
#   /0 → a fila do Celery e o resultado das tarefas; /1 → a cache do Django
REDIS_URL = env("REDIS_URL", default="redis://localhost:6379")

# Celery (config/celery.py lê tudo o que começa por CELERY_)
CELERY_BROKER_URL = f"{REDIS_URL}/0"
CELERY_RESULT_BACKEND = f"{REDIS_URL}/0"
CELERY_TASK_ACKS_LATE = True  # confirma a mensagem só quando a tarefa acaba
CELERY_TASK_SOFT_TIME_LIMIT = 240  # segundos: exceção dentro da tarefa
CELERY_TASK_TIME_LIMIT = 300  # segundos: o worker mata a tarefa
# Com o Redis em baixo, desiste depressa. Por omissão são 20 tentativas, uma por segundo: quem
# pagasse nesse momento ficava 19 segundos à espera da resposta.
CELERY_RESULT_BACKEND_TRANSPORT_OPTIONS = {"retry_policy": {"max_retries": 1}}
CELERY_RESULT_EXPIRES = 3600  # o estado e o resultado de uma tarefa ficam 1 h no Redis
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True  # o worker espera pelo Redis ao arrancar
CELERY_WORKER_HIJACK_ROOT_LOGGER = False  # os logs do worker usam o LOGGING de baixo (JSON)
CELERY_WORKER_REDIRECT_STDOUTS = False  # os emails da consola saem legíveis, fora do JSON
CELERY_TIMEZONE = TIME_ZONE

# M3 (extra): uma encomenda por pagar tem as viaturas reservadas. Ao fim deste prazo é cancelada
# e o stock volta. O serviço "beat" do Compose põe a tarefa na fila de 15 em 15 minutos.
ORDER_EXPIRES_HOURS = env.int("ORDER_EXPIRES_HOURS", default=48)
CELERY_BEAT_SCHEDULE = {
    "expire-pending-orders": {
        "task": "shop.tasks.expire_pending_orders",
        "schedule": crontab(minute="*/15"),
        # Se o worker esteve parado, não corre uma vez por cada quarto de hora perdido.
        "options": {"expires": 14 * 60},
    },
}

# A cache é partilhada pelos 3 processos do Gunicorn e pelo worker: o limite de tentativas de
# login passa a contar por IP e não por processo (com a cache em memória eram 3 × 10/minuto).
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{REDIS_URL}/1",
    }
}

# Ficha 03 · Parte 1: tempos de vida e rotação dos tokens
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": True,  # cada refresh devolve um refresh novo
    "BLACKLIST_AFTER_ROTATION": True,  # o refresh antigo deixa de servir
    "UPDATE_LAST_LOGIN": True,
}

# Ficha 06: logs para o stdout; quem os guarda é a plataforma (Docker, Loki, ELK).
#   LOG_JSON=true  → uma linha de JSON por evento (o valor por omissão, e o de produção)
#   LOG_JSON=false → texto legível (é o que dev.py usa, a não ser que o .env diga true)
LOG_JSON = env.bool("LOG_JSON", default=True)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {"()": "core.logs.JsonFormatter"},
        "text": {"format": "{asctime} {levelname:<7} {name} {message}", "style": "{"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json" if LOG_JSON else "text",
        },
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        # O runserver já escreve a sua própria linha por pedido: fica só com os avisos.
        "django.server": {"level": "WARNING"},
    },
}

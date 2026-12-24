"""Configurações do portal. Segredos vêm sempre de variáveis de ambiente."""
import os
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent

DEBUG = os.environ.get("DJANGO_DEBUG", "0") == "1"
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured(
            "Defina DJANGO_SECRET_KEY, ou DJANGO_DEBUG=1 para rodar a demonstração local."
        )
    SECRET_KEY = "chave-usada-somente-na-demonstracao-local"

ALLOWED_HOSTS = [h for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if h]
CSRF_TRUSTED_ORIGINS = [
    o for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o
]
if DEBUG:
    ALLOWED_HOSTS += ["localhost", "127.0.0.1", "[::1]"]
    # Endereço do GitHub Codespaces, caso a demonstração rode por lá.
    if os.environ.get("CODESPACES") == "true":
        ALLOWED_HOSTS.append(".app.github.dev")
        CSRF_TRUSTED_ORIGINS.append("https://*.app.github.dev")

INSTALLED_APPS = [
    "redacao.apps.RedacaoConfig",
    "wagtail.contrib.redirects",
    "wagtail.contrib.routable_page",
    "wagtail.contrib.sitemaps",
    "wagtail.embeds",
    "wagtail.sites",
    "redacao.apps.EquipeConfig",
    "wagtail.snippets",
    "wagtail.documents",
    "wagtail.images",
    "wagtail.search",
    "wagtail.admin",
    "wagtail",
    "modelcluster",
    "taggit",
    "axes",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.humanize",
    "django.contrib.staticfiles",
    "django.contrib.sitemaps",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "redacao.protecao.Cabecalhos",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django_otp.middleware.OTPMiddleware",
    "redacao.protecao.DuasEtapas",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "wagtail.contrib.redirects.middleware.RedirectMiddleware",
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "redacao.contexto.site",
            ]
        },
    }
]

# SQLite na demonstração; PostgreSQL quando DATABASE_URL for definida.
DATABASES = {
    "default": dj_database_url.config(default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": f"django.contrib.auth.password_validation.{nome}", "OPTIONS": opcoes}
    for nome, opcoes in (
        ("UserAttributeSimilarityValidator", {}),
        ("MinimumLengthValidator", {"min_length": 12}),
        ("CommonPasswordValidator", {}),
        ("NumericPasswordValidator", {}),
    )
]
# Código do celular além da senha. Desligado só na demonstração, para facilitar a apresentação.
DUAS_ETAPAS = os.environ.get("DJANGO_DUAS_ETAPAS", "0" if DEBUG else "1") == "1"
SESSION_COOKIE_AGE = 12 * 60 * 60  # a sessão vale um turno de trabalho

# Quantos proxies nossos ficam na frente do sistema (Nginx, Cloudflare...). Zero: nenhum.
PROXIES = int(os.environ.get("DJANGO_PROXIES", "0" if DEBUG else "1"))
# Cinco senhas erradas bloqueiam aquele usuário naquele endereço por uma hora.
AXES_FAILURE_LIMIT = 5
AXES_COOLOFF_TIME = 1
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
AXES_CLIENT_IP_CALLABLE = "redacao.protecao.ip_do_visitante"
AXES_LOCKOUT_TEMPLATE = "redacao/bloqueio.html"

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Belem"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "static_coletado"
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

# Avisos por e-mail: desligados na demonstração, SMTP em produção.
if DEBUG:
    EMAIL_BACKEND = "django.core.mail.backends.dummy.EmailBackend"
else:
    EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
    EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
    EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
    EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
    EMAIL_USE_TLS = True
    DEFAULT_FROM_EMAIL = os.environ.get("EMAIL_REMETENTE", "nao-responda@localhost")

# Cópias de segurança. Em produção, aponte para outro disco ou para a nuvem.
PASTA_COPIAS = Path(os.environ.get("PASTA_COPIAS", BASE_DIR / "copias"))
COPIAS_GUARDADAS = int(os.environ.get("COPIAS_GUARDADAS", "30"))

WAGTAIL_GRAVATAR_PROVIDER_URL = None  # não envia e-mails da equipe a terceiros
WAGTAIL_ALLOW_UNICODE_SLUGS = False  # endereços sem acento
# Nome do jornal: títulos, RSS, painel e textos saem todos daqui.
NOME_DO_JORNAL = "ABC"
WAGTAIL_SITE_NAME = NOME_DO_JORNAL
OTP_TOTP_ISSUER = f"Redação {NOME_DO_JORNAL}"
WAGTAILADMIN_USER_LOGIN_FORM = "redacao.entrada.Entrada"
WAGTAILADMIN_BASE_URL = os.environ.get("SITE_URL", "http://localhost:8000")
WAGTAILIMAGES_IMAGE_MODEL = "redacao.Foto"
WAGTAILIMAGES_EXTENSIONS = ["jpg", "jpeg", "png", "webp", "gif"]
WAGTAILIMAGES_MAX_UPLOAD_SIZE = 20 * 1024 * 1024
WAGTAILIMAGES_MAX_IMAGE_PIXELS = 100_000_000
WAGTAILDOCS_EXTENSIONS = ["pdf", "csv", "xlsx", "docx", "odt", "ods"]
TAGGIT_CASE_INSENSITIVE = True
TAGGIT_STRIP_UNICODE_WHEN_SLUGIFYING = True
WAGTAILSEARCH_BACKENDS = {
    "default": {
        "BACKEND": "wagtail.search.backends.database",
        "SEARCH_CONFIG": "portuguese",
    }
}

if not DEBUG:
    if PROXIES:  # sem proxy, qualquer visitante poderia forjar este cabeçalho
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = os.environ.get("DJANGO_SSL_REDIRECT", "1") == "1"
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SEGUNDOS", 30 * 24 * 60 * 60))
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

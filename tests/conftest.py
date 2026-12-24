import pytest

from redacao.models import Autor
from redacao.preparo import preparar


@pytest.fixture(autouse=True)
def midia(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "midia"
    settings.PASTA_COPIAS = tmp_path / "copias"
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def capa():
    return preparar()


@pytest.fixture
def autor():
    return Autor.objects.create(nome="Ana", slug="ana")

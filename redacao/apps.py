from django.apps import AppConfig


class RedacaoConfig(AppConfig):
    name = "redacao"
    verbose_name = "Redação"

    def ready(self):
        from . import verificacoes  # noqa: F401

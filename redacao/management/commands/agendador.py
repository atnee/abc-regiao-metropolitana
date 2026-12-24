import time

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

HORA_DA_ROTINA = 3  # de madrugada, com a redação parada


class Command(BaseCommand):
    help = "Publica matérias agendadas a cada minuto e, às 3h, faz a cópia e a limpeza do dia."

    def _tentar(self, comando):
        try:
            call_command(comando)
        except Exception as erro:  # uma falha não pode parar as próximas
            self.stderr.write(f"Agendador, {comando}: {erro}")

    def handle(self, *args, **opcoes):
        agora = timezone.localtime()
        feita_em = agora.date() if agora.hour >= HORA_DA_ROTINA else None
        try:
            while True:
                close_old_connections()
                self._tentar("publish_scheduled")
                agora = timezone.localtime()
                if agora.hour >= HORA_DA_ROTINA and feita_em != agora.date():
                    feita_em = agora.date()
                    if not settings.DEBUG:
                        self._tentar("copiar")
                    self._tentar("manutencao")
                time.sleep(60)
        except KeyboardInterrupt:
            pass

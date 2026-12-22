import time

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import close_old_connections


class Command(BaseCommand):
    help = "Publica matérias agendadas a cada minuto. Substitui o cron na demonstração."

    def handle(self, *args, **opcoes):
        try:
            while True:
                close_old_connections()
                try:
                    call_command("publish_scheduled")
                except Exception as erro:  # uma falha não pode parar as próximas
                    self.stderr.write(f"Agendador: {erro}")
                time.sleep(60)
        except KeyboardInterrupt:
            pass

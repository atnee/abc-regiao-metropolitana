from datetime import timedelta

from axes.models import AccessAttempt, AccessFailureLog, AccessLog
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import timezone

from redacao.consultas import resumir_leituras

DIAS_DE_REGISTRO = 190  # pouco mais de seis meses de registros de acesso ao painel


class Command(BaseCommand):
    help = "Limpeza diária: sessões vencidas, registros antigos de acesso e leituras por hora."

    def handle(self, *args, **opcoes):
        call_command("clearsessions")
        limite = timezone.now() - timedelta(days=DIAS_DE_REGISTRO)
        registros = sum(
            modelo.objects.filter(attempt_time__lt=limite).delete()[0]
            for modelo in (AccessLog, AccessAttempt, AccessFailureLog)
        )
        self.stdout.write(self.style.SUCCESS(
            f"Registros apagados: {registros}. Dias de leitura resumidos: {resumir_leituras()}."
        ))

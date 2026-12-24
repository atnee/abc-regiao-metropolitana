"""Segunda etapa do login: código de seis números gerado no celular."""
import secrets

import segno
from django import forms
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django_otp import login as confirmar_sessao
from django_otp import match_token
from django_otp.plugins.otp_static.models import StaticDevice
from django_otp.plugins.otp_totp.models import TOTPDevice

CODIGOS_RESERVA = 8


class CodigoForm(forms.Form):
    codigo = forms.CharField(
        label="Código", max_length=20,
        widget=forms.TextInput(attrs={
            "autocomplete": "one-time-code", "autofocus": True, "spellcheck": "false",
        }),
    )

    def clean_codigo(self):
        return self.cleaned_data["codigo"].replace(" ", "").replace("-", "").lower()


@transaction.atomic
def _criar_reserva(usuario):
    """Códigos de uso único para quando o celular se perde."""
    StaticDevice.objects.filter(user=usuario).delete()
    aparelho = StaticDevice.objects.create(user=usuario, name="Códigos de reserva")
    letras = "abcdefghjkmnpqrstuvwxyz23456789"
    codigos = ["".join(secrets.choice(letras) for _ in range(10)) for _ in range(CODIGOS_RESERVA)]
    for codigo in codigos:
        aparelho.token_set.create(token=codigo)
    return [f"{c[:5]}-{c[5:]}" for c in codigos]


def _destino(request):
    proximo = request.POST.get("next") or request.GET.get("next") or ""
    seguro = url_has_allowed_host_and_scheme(
        proximo, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    )
    return proximo if seguro else "/painel/"


@never_cache
@login_required(login_url="wagtailadmin_login")
def verificacao(request):
    usuario, destino = request.user, _destino(request)
    if usuario.is_verified():
        return redirect(destino)
    form = CodigoForm(request.POST or None)
    contexto = {"form": form, "destino": destino, "jornal": settings.NOME_DO_JORNAL}

    if TOTPDevice.objects.filter(user=usuario, confirmed=True).exists():
        if form.is_valid():
            aparelho = match_token(usuario, form.cleaned_data["codigo"])
            if aparelho:
                request.session.cycle_key()
                confirmar_sessao(request, aparelho)
                return redirect(destino)
            form.add_error("codigo", "Código errado ou vencido. Espere o próximo e tente de novo.")
        return render(request, "redacao/verificacao.html", contexto)

    aparelho, _ = TOTPDevice.objects.get_or_create(
        user=usuario, confirmed=False, defaults={"name": "Celular"}
    )
    if form.is_valid():
        if aparelho.verify_token(form.cleaned_data["codigo"]):
            aparelho.confirmed = True
            aparelho.save()
            request.session.cycle_key()
            confirmar_sessao(request, aparelho)
            contexto["reserva"] = _criar_reserva(usuario)
            return render(request, "redacao/verificacao.html", contexto)
        form.add_error("codigo", "Código errado ou vencido. Espere o próximo e tente de novo.")
    contexto["qr"] = segno.make(aparelho.config_url).svg_data_uri(scale=5, border=2)
    contexto["chave"] = aparelho.config_url.split("secret=")[1].split("&")[0]
    return render(request, "redacao/verificacao.html", contexto)

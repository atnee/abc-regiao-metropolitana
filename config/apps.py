from wagtail.users.apps import WagtailUsersAppConfig


class UsuariosConfig(WagtailUsersAppConfig):
    user_viewset = "redacao.usuarios.UsuarioViewSet"

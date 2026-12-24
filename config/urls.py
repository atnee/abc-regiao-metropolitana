from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path
from wagtail import urls as wagtail_urls
from wagtail.admin import urls as wagtailadmin_urls
from wagtail.contrib.sitemaps.views import index as sitemap_indice
from wagtail.contrib.sitemaps.views import sitemap
from wagtail.documents import urls as wagtaildocs_urls

from redacao import api, duas_etapas, feeds, views

urlpatterns = [
    path("painel/verificacao/", duas_etapas.verificacao, name="verificacao"),
    path("painel/", include(wagtailadmin_urls)),
    path("documentos/", include(wagtaildocs_urls)),
    path("api/v1/", include(api.urlpatterns)),
    path("busca/", views.busca, name="busca"),
    path("autor/<slug:slug>/", views.por_autor, name="autor"),
    path("lugar/<slug:slug>/", views.por_lugar, name="lugar"),
    path("assunto/<slug:slug>/", views.por_assunto, name="assunto"),
    path("rss/", feeds.Ultimas(), name="rss"),
    path("rss/<slug:slug>/", feeds.PorEditoria(), name="rss-editoria"),
    path("robots.txt", views.robots, name="robots"),
    path("sitemap-noticias.xml", feeds.sitemap_noticias, name="sitemap-noticias"),
    path("sitemap.xml", sitemap_indice,
         {"sitemaps": feeds.MAPAS, "sitemap_url_name": "sitemap-parte"}, name="sitemap"),
    path("sitemap-<section>.xml", sitemap, {"sitemaps": feeds.MAPAS}, name="sitemap-parte"),
]
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
urlpatterns += [path("", include(wagtail_urls))]

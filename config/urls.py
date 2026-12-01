from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger'),
    path('api/auth/', include('accounts.urls')),
    path('api/', include('ads.urls')),
    path('ads/new/', TemplateView.as_view(template_name='ad_create.html'), name='ad_create_page'),
    path('ads/<int:pk>/', TemplateView.as_view(template_name='ad_detail.html'), name='ad_detail_page'),
    path('returns/<int:pk>/', TemplateView.as_view(template_name='return_detail.html'), name='return_detail_page'),
    path('cabinet/', TemplateView.as_view(template_name='cabinet.html'), name='cabinet_page'),
    path('moderation/', TemplateView.as_view(template_name='moderation.html'), name='moderation_page'),
    
    path('', TemplateView.as_view(template_name='index.html'), name='index'),
    path('login/', TemplateView.as_view(template_name='login.html'), name='login_page'),
    path('register/', TemplateView.as_view(template_name='register.html'), name='register_page'),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
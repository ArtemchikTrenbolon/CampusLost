from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views, views_cabinet, views_returns

router = DefaultRouter()
router.register('ads', views.AdViewSet, basename='ad')
router.register('returns', views_returns.ReturnRequestViewSet, basename='return')

urlpatterns = [
    path('categories/', views.CategoryListView.as_view(), name='categories'),
    path('buildings/', views.BuildingListView.as_view(), name='buildings'),
    path('cabinet/stats/', views_cabinet.StatsView.as_view(), name='cabinet-stats'),
    path('cabinet/reviews/', views_cabinet.ReceivedReviewsView.as_view(), name='cabinet-reviews'),
    path('notifications/', views_cabinet.NotificationListView.as_view(), name='notifications'),
    path('notifications/read-all/', views_cabinet.NotificationReadAllView.as_view(), name='notifications-read-all'),
    path('', include(router.urls)),
]
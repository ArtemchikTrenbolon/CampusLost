from django.db.models import Avg, Count, Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Ad, Notification, ReturnRequest, Review
from .serializers_cabinet import NotificationSerializer, ReceivedReviewSerializer


class StatsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        """Статистика пользователя для личного кабинета."""
        user = request.user
        ads = Ad.objects.filter(author=user)
        returns = ReturnRequest.objects.filter(Q(lost_ad__author=user) | Q(found_ad__author=user))
        rating = Review.objects.filter(target_user=user).aggregate(avg=Avg('rating'), cnt=Count('id'))

        return Response({
            'ads_total': ads.count(),
            'ads_active': ads.filter(status=Ad.Status.ACTIVE).count(),
            'ads_pending': ads.filter(status=Ad.Status.PENDING).count(),
            'returns_completed': returns.filter(status=ReturnRequest.Status.COMPLETED).count(),
            'returns_in_progress': returns.filter(
                status__in=[ReturnRequest.Status.REQUESTED, ReturnRequest.Status.CONTACT]).count(),
            'rating_avg': round(rating['avg'], 1) if rating['avg'] else None,
            'reviews_count': rating['cnt'],
            'unread_notifications': Notification.objects.filter(user=user, is_read=False).count(),
        })


class ReceivedReviewsView(generics.ListAPIView):
    """Отзывы, которые оставили обо мне."""
    serializer_class = ReceivedReviewSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return (Review.objects
                .filter(target_user=self.request.user)
                .select_related('author')
                .order_by('-created_at'))


class NotificationListView(generics.ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return Notification.objects.filter(user=self.request.user)[:50]


class NotificationReadAllView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        """Отметить все уведомления прочитанными."""
        Notification.objects.filter(user=request.user, is_read=False).update(is_read=True)
        return Response(status=status.HTTP_204_NO_CONTENT)
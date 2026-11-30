from django.db import transaction
from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from accounts.permissions import IsModerator

from .models import Ad, ModerationAction, Notification, ReturnRequest
from .serializers import AdSerializer


class RemoveSerializer(serializers.Serializer):
    reason = serializers.CharField(min_length=5, max_length=500)


def _notify(user, text):
    Notification.objects.create(user=user, text=text[:255])


@extend_schema_view(list=extend_schema(parameters=[
    OpenApiParameter('status', str, description='pending (по умолчанию), active, removed, in_return, returned'),
]))
class ModerationAdViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = AdSerializer
    permission_classes = [IsModerator]
    pagination_class = None

    def get_queryset(self):
        qs = (Ad.objects
              .select_related('category', 'building', 'location', 'author')
              .prefetch_related('photos'))
        if self.action == 'list':
            status_value = self.request.query_params.get('status', Ad.Status.PENDING)
            if status_value not in Ad.Status.values:
                status_value = Ad.Status.PENDING
            return qs.filter(status=status_value).order_by('created_at')
        return qs

    @extend_schema(request=None, responses=AdSerializer)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def approve(self, request, pk=None):
        """Одобрить объявление: оно появится в ленте, запустится подбор совпадений."""
        ad = self.get_object()
        if ad.status != Ad.Status.PENDING:
            return Response({'detail': 'Одобрить можно только объявление на проверке'},
                            status=status.HTTP_400_BAD_REQUEST)
        ad.status = Ad.Status.ACTIVE
        ad.save()  # save() запускает подбор совпадений через сигнал
        ModerationAction.objects.create(ad=ad, moderator=request.user,
                                        action=ModerationAction.Action.APPROVED)
        _notify(ad.author, f'Ваше объявление «{ad.title}» прошло проверку и опубликовано.')
        return Response(AdSerializer(ad, context={'request': request}).data)

    @extend_schema(request=RemoveSerializer, responses=AdSerializer)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def remove(self, request, pk=None):
        """Снять объявление с публикации с указанием причины."""
        ad = self.get_object()
        if ad.status in (Ad.Status.REMOVED, Ad.Status.RETURNED):
            return Response({'detail': 'Это объявление нельзя снять'},
                            status=status.HTTP_400_BAD_REQUEST)
        serializer = RemoveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reason = serializer.validated_data['reason']

        # Если по объявлению шёл возврат, отменяем его и освобождаем второе объявление
        open_returns = (ReturnRequest.objects
                        .filter(Q(lost_ad=ad) | Q(found_ad=ad),
                                status__in=[ReturnRequest.Status.REQUESTED,
                                            ReturnRequest.Status.CONTACT])
                        .select_related('lost_ad__author', 'found_ad__author'))
        for ret in open_returns:
            ret.status = ReturnRequest.Status.CANCELLED
            ret.save(update_fields=['status'])
            other_ad = ret.found_ad if ret.lost_ad_id == ad.id else ret.lost_ad
            Ad.objects.filter(id=other_ad.id, status=Ad.Status.IN_RETURN).update(status=Ad.Status.ACTIVE)
            _notify(other_ad.author, f'Возврат по объявлению «{other_ad.title}» отменён: '
                                     'второе объявление снято модератором.')

        ad.status = Ad.Status.REMOVED
        ad.save()
        ModerationAction.objects.create(ad=ad, moderator=request.user,
                                        action=ModerationAction.Action.REMOVED, reason=reason)
        _notify(ad.author, f'Ваше объявление «{ad.title}» снято модератором. Причина: {reason}')
        return Response(AdSerializer(ad, context={'request': request}).data)
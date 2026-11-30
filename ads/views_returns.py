from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Ad, Message, Notification, ReturnRequest, Review
from .serializers_returns import (MessageSerializer, ReturnCreateSerializer,
                                  ReturnRequestSerializer, ReviewSerializer)


def _notify(user, text):
    Notification.objects.create(user=user, text=text[:255])


def _is_participant(ret, user):
    return user.id in (ret.lost_ad.author_id, ret.found_ad.author_id)


def _other_party(ret, user):
    """Возвращает (второй участник, его объявление)."""
    if ret.lost_ad.author_id == user.id:
        return ret.found_ad.author, ret.found_ad
    return ret.lost_ad.author, ret.lost_ad


class ReturnRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                           viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    pagination_class = None

    def get_serializer_class(self):
        if self.action == 'create':
            return ReturnCreateSerializer
        return ReturnRequestSerializer

    def get_queryset(self):
        user = self.request.user
        qs = (ReturnRequest.objects
              .select_related('lost_ad__author', 'found_ad__author', 'initiator')
              .order_by('-created_at'))
        if user.is_moderator:
            return qs
        return qs.filter(Q(lost_ad__author=user) | Q(found_ad__author=user))

    @extend_schema(request=ReturnCreateSerializer, responses={201: ReturnRequestSerializer})
    @transaction.atomic
    def create(self, request):
        """Запросить возврат по паре «потерял / нашёл»."""
        serializer = ReturnCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        lost = serializer.validated_data['lost_ad']
        found = serializer.validated_data['found_ad']

        ret = ReturnRequest.objects.create(lost_ad=lost, found_ad=found, initiator=request.user)
        # update() не вызывает сигналы, поэтому подбор совпадений не перезапускается
        Ad.objects.filter(id__in=[lost.id, found.id]).update(status=Ad.Status.IN_RETURN)

        other, other_ad = _other_party(ret, request.user)
        _notify(other, f'По вашему объявлению «{other_ad.title}» запрошен возврат. '
                       'Откройте запрос и подтвердите контакт.')
        return Response(ReturnRequestSerializer(ret, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=ReturnRequestSerializer)
    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        """Вторая сторона принимает запрос: открывается контакт."""
        ret = self.get_object()
        if not _is_participant(ret, request.user) or ret.initiator_id == request.user.id:
            return Response({'detail': 'Принять запрос может только вторая сторона'},
                            status=status.HTTP_403_FORBIDDEN)
        if ret.status != ReturnRequest.Status.REQUESTED:
            return Response({'detail': 'Запрос уже обработан'}, status=status.HTTP_400_BAD_REQUEST)

        ret.status = ReturnRequest.Status.CONTACT
        ret.save(update_fields=['status'])
        _, my_ad = _other_party(ret, ret.initiator)
        _notify(ret.initiator, f'Запрос по объявлению «{my_ad.title}» принят. '
                               'Контакт установлен, можно договариваться о встрече.')
        return Response(ReturnRequestSerializer(ret, context={'request': request}).data)

    @extend_schema(request=None, responses=ReturnRequestSerializer)
    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """Отменить возврат: объявления снова становятся активными."""
        ret = self.get_object()
        if not _is_participant(ret, request.user):
            return Response({'detail': 'Отменить запрос может только участник'},
                            status=status.HTTP_403_FORBIDDEN)
        if ret.status not in (ReturnRequest.Status.REQUESTED, ReturnRequest.Status.CONTACT):
            return Response({'detail': 'Запрос уже завершён или отменён'},
                            status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            ret.status = ReturnRequest.Status.CANCELLED
            ret.save(update_fields=['status'])
            (Ad.objects
             .filter(id__in=[ret.lost_ad_id, ret.found_ad_id], status=Ad.Status.IN_RETURN)
             .update(status=Ad.Status.ACTIVE))

        other, other_ad = _other_party(ret, request.user)
        _notify(other, f'Запрос возврата по объявлению «{other_ad.title}» отменён. '
                       'Объявление снова доступно в ленте.')
        return Response(ReturnRequestSerializer(ret, context={'request': request}).data)

    @extend_schema(methods=['GET'], responses=MessageSerializer(many=True))
    @extend_schema(methods=['POST'], request=MessageSerializer, responses={201: MessageSerializer})
    @action(detail=True, methods=['get', 'post'])
    def messages(self, request, pk=None):
        """Чат между сторонами: читать могут участники и модераторы, писать только участники."""
        ret = self.get_object()

        if request.method == 'GET':
            qs = ret.messages.select_related('sender')
            return Response(MessageSerializer(qs, many=True, context={'request': request}).data)

        if not _is_participant(ret, request.user):
            return Response({'detail': 'Писать в чат могут только участники возврата'},
                            status=status.HTTP_403_FORBIDDEN)
        if ret.status != ReturnRequest.Status.CONTACT:
            return Response({'detail': 'Чат доступен после того, как вторая сторона приняла запрос'},
                            status=status.HTTP_400_BAD_REQUEST)

        serializer = MessageSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        message = serializer.save(return_request=ret, sender=request.user)

        other, other_ad = _other_party(ret, request.user)
        _notify(other, f'Новое сообщение по возврату «{other_ad.title}»')
        return Response(MessageSerializer(message, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses=ReturnRequestSerializer)
    @action(detail=True, methods=['post'])
    @transaction.atomic
    def confirm(self, request, pk=None):
        """Подтвердить передачу (нашедший) или получение (потерявший). Нужны оба подтверждения."""
        ret = self.get_object()
        if not _is_participant(ret, request.user):
            return Response({'detail': 'Подтверждать может только участник возврата'},
                            status=status.HTTP_403_FORBIDDEN)
        if ret.status != ReturnRequest.Status.CONTACT:
            return Response({'detail': 'Подтверждение доступно после установки контакта'},
                            status=status.HTTP_400_BAD_REQUEST)

        is_owner = ret.lost_ad.author_id == request.user.id
        if (is_owner and ret.owner_confirmed) or (not is_owner and ret.finder_confirmed):
            return Response({'detail': 'Вы уже подтвердили'}, status=status.HTTP_400_BAD_REQUEST)

        if is_owner:
            ret.owner_confirmed = True
        else:
            ret.finder_confirmed = True

        other, other_ad = _other_party(ret, request.user)
        if ret.owner_confirmed and ret.finder_confirmed:
            ret.status = ReturnRequest.Status.COMPLETED
            ret.completed_at = timezone.now()
            (Ad.objects
             .filter(id__in=[ret.lost_ad_id, ret.found_ad_id])
             .update(status=Ad.Status.RETURNED))
            _notify(ret.lost_ad.author, f'Возврат по объявлению «{ret.lost_ad.title}» завершён. '
                                        'Оставьте отзыв о второй стороне.')
            _notify(ret.found_ad.author, f'Возврат по объявлению «{ret.found_ad.title}» завершён. '
                                         'Оставьте отзыв о второй стороне.')
        else:
            who = 'Владелец подтвердил получение вещи' if is_owner else 'Нашедший подтвердил передачу вещи'
            _notify(other, f'{who} («{other_ad.title}»). Подтвердите и вы, чтобы завершить возврат.')

        ret.save()
        return Response(ReturnRequestSerializer(ret, context={'request': request}).data)

    @extend_schema(request=ReviewSerializer, responses={201: ReviewSerializer})
    @action(detail=True, methods=['post'])
    def review(self, request, pk=None):
        """Оценить вторую сторону после завершённого возврата (один отзыв от каждого участника)."""
        ret = self.get_object()
        if not _is_participant(ret, request.user):
            return Response({'detail': 'Оставить отзыв может только участник возврата'},
                            status=status.HTTP_403_FORBIDDEN)
        if ret.status != ReturnRequest.Status.COMPLETED:
            return Response({'detail': 'Отзыв можно оставить после завершения возврата'},
                            status=status.HTTP_400_BAD_REQUEST)
        if Review.objects.filter(return_request=ret, author=request.user).exists():
            return Response({'detail': 'Вы уже оставили отзыв'}, status=status.HTTP_400_BAD_REQUEST)

        serializer = ReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target, target_ad = _other_party(ret, request.user)
        review = serializer.save(return_request=ret, author=request.user, target_user=target)
        _notify(target, f'Вам оставили отзыв по возврату «{target_ad.title}»: {review.rating} из 5')
        return Response(ReviewSerializer(review).data, status=status.HTTP_201_CREATED)
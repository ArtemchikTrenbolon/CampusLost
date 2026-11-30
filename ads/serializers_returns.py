from rest_framework import serializers

from .models import Ad, Match, Message, ReturnRequest, Review


class ReturnCreateSerializer(serializers.Serializer):
    lost_ad = serializers.PrimaryKeyRelatedField(
        queryset=Ad.objects.filter(type=Ad.Type.LOST, status=Ad.Status.ACTIVE))
    found_ad = serializers.PrimaryKeyRelatedField(
        queryset=Ad.objects.filter(type=Ad.Type.FOUND, status=Ad.Status.ACTIVE))

    def validate(self, attrs):
        user = self.context['request'].user
        lost, found = attrs['lost_ad'], attrs['found_ad']
        if user.id not in (lost.author_id, found.author_id):
            raise serializers.ValidationError('Начать возврат можно только по своему объявлению')
        if lost.author_id == found.author_id:
            raise serializers.ValidationError('Нельзя связать два своих объявления')
        has_match = (Match.objects
                     .filter(lost_ad=lost, found_ad=found)
                     .exclude(status=Match.Status.DISMISSED)
                     .exists())
        if not has_match:
            raise serializers.ValidationError('Для этих объявлений нет подобранного совпадения')
        return attrs


class ReturnRequestSerializer(serializers.ModelSerializer):
    lost_ad_title = serializers.CharField(source='lost_ad.title', read_only=True)
    found_ad_title = serializers.CharField(source='found_ad.title', read_only=True)
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    my_role = serializers.SerializerMethodField()
    other_user = serializers.SerializerMethodField()
    is_initiator = serializers.SerializerMethodField()
    my_review = serializers.SerializerMethodField()

    class Meta:
        model = ReturnRequest
        fields = (
            'id', 'lost_ad', 'lost_ad_title', 'found_ad', 'found_ad_title',
            'status', 'status_display', 'finder_confirmed', 'owner_confirmed',
            'my_role', 'is_initiator', 'other_user', 'my_review', 'created_at', 'completed_at',
        )
        read_only_fields = fields

    def get_my_role(self, obj) -> str:
        user = self.context['request'].user
        if obj.lost_ad.author_id == user.id:
            return 'owner'      # потерял вещь
        if obj.found_ad.author_id == user.id:
            return 'finder'     # нашёл вещь
        return 'moderator'

    def get_is_initiator(self, obj) -> bool:
        return obj.initiator_id == self.context['request'].user.id

    def get_my_review(self, obj) -> dict | None:
        user = self.context['request'].user
        review = next((r for r in obj.reviews.all() if r.author_id == user.id), None)
        if not review:
            return None
        return {'rating': review.rating, 'comment': review.comment}

    def get_other_user(self, obj) -> dict:
        user = self.context['request'].user
        if obj.lost_ad.author_id == user.id:
            other = obj.found_ad.author
        elif obj.found_ad.author_id == user.id:
            other = obj.lost_ad.author
        else:
            return {}
        name = f'{other.first_name} {other.last_name}'.strip() or 'Пользователь'
        # Почту показываем только после того, как вторая сторона приняла запрос
        shared = obj.status in (ReturnRequest.Status.CONTACT, ReturnRequest.Status.COMPLETED)
        return {'id': other.id, 'name': name, 'email': other.email if shared else None}

class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ('id', 'text', 'sender', 'sender_name', 'is_mine', 'created_at')
        read_only_fields = ('id', 'sender', 'sender_name', 'is_mine', 'created_at')

    def get_sender_name(self, obj) -> str:
        name = f'{obj.sender.first_name} {obj.sender.last_name}'.strip()
        return name or 'Пользователь'

    def get_is_mine(self, obj) -> bool:
        return obj.sender_id == self.context['request'].user.id

    def validate_text(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError('Сообщение не может быть пустым')
        if len(value) > 1000:
            raise serializers.ValidationError('Сообщение длиннее 1000 символов')
        return value

class ReviewSerializer(serializers.ModelSerializer):
    rating = serializers.IntegerField(min_value=1, max_value=5)

    class Meta:
        model = Review
        fields = ('id', 'rating', 'comment', 'created_at')
        read_only_fields = ('id', 'created_at')
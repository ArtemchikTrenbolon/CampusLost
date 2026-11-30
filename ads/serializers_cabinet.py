from rest_framework import serializers

from .models import Notification, Review


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ('id', 'text', 'is_read', 'created_at')


class ReceivedReviewSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ('id', 'rating', 'comment', 'author_name', 'created_at')

    def get_author_name(self, obj) -> str:
        first = obj.author.first_name
        last = obj.author.last_name
        return f'{first} {last[:1]}.'.strip() if last else (first or 'Пользователь')
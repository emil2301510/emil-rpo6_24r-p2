from rest_framework import serializers
from .models import Ad


class AdSerializer(serializers.ModelSerializer):
    author = serializers.StringRelatedField(read_only=True)
    category_name = serializers.CharField(source='category.name', read_only=True)
    city_name = serializers.CharField(source='city.name', read_only=True)

    class Meta:
        model = Ad
        fields = [
            'id', 'uuid', 'title', 'description', 'price',
            'author', 'category', 'category_name', 'city', 'city_name',
            'image', 'is_top', 'is_moderated', 'created_at',
        ]
        read_only_fields = ['uuid', 'author', 'is_moderated', 'created_at']

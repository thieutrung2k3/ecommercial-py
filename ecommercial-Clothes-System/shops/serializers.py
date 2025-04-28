from django.contrib.auth import get_user_model
from rest_framework import serializers
# Import your existing serializers
from .models import Shop, ShopSetting, ShopFollower, SizeChart

User = get_user_model()

class UserAccountSerializer(serializers.ModelSerializer):
    """Serializer to return basic user account information"""
    class Meta:
        model = User
        fields = ['id', 'email', 'full_name', 'avatar', 'phone', 'role', 'status', 'created_at']
        read_only_fields = fields  # Make all fields read-only

class ShopCreateSerializer(serializers.ModelSerializer):
    shipping_policy = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    return_policy = serializers.CharField(required=False, allow_null=True, allow_blank=True)
    bank_account_info = serializers.CharField(required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = Shop
        fields = ['name', 'description', 'logo', 'banner', 'shipping_policy', 'return_policy', 'bank_account_info']

    def create(self, validated_data):
        # Extract ShopSetting fields
        shipping_policy = validated_data.pop('shipping_policy', None)
        return_policy = validated_data.pop('return_policy', None)
        bank_account_info = validated_data.pop('bank_account_info', None)

        # Get the user from the context
        user = self.context['request'].user

        # Create the shop with the owner set to the current user
        shop = Shop.objects.create(owner=user, **validated_data)

        # Create shop settings
        ShopSetting.objects.create(
            shop=shop,
            shipping_policy=shipping_policy,
            return_policy=return_policy,
            bank_account_info=bank_account_info
        )

        return shop

# Add these serializers to your existing file

class ShopSettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShopSetting
        fields = ['shipping_policy', 'return_policy', 'bank_account_info']


class ShopDetailSerializer(serializers.ModelSerializer):
    owner = serializers.SerializerMethodField()
    settings = ShopSettingSerializer(source='shopsetting', read_only=True)
    follower_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Shop
        fields = ['id', 'name', 'description', 'logo', 'banner', 'status', 
                  'rating', 'owner', 'created_at', 'updated_at', 'settings',
                  'follower_count']
    
    def get_owner(self, obj):
        return {
            'id': obj.owner.id,
            'username': obj.owner.username,
            'email': obj.owner.email
        }
    
    def get_follower_count(self, obj):
        return obj.followers.count()


class ShopListSerializer(serializers.ModelSerializer):
    owner_name = serializers.CharField(source='owner.username', read_only=True)
    
    class Meta:
        model = Shop
        fields = ['id', 'name', 'logo', 'banner', 'status', 'rating', 'owner_name', 'created_at']


class ShopFollowerSerializer(serializers.ModelSerializer):
    """Serializer for shop followers with detailed user information"""
    user = UserAccountSerializer(read_only=True)
    
    class Meta:
        model = ShopFollower
        fields = ['id', 'user', 'shop', 'created_at']
        read_only_fields = fields


class ShopSettingUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = ShopSetting
        fields = ['shipping_policy', 'return_policy', 'bank_account_info']

class ShopUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Shop
        fields = ['name', 'description', 'status']

class SizeChartSerializer(serializers.ModelSerializer):
    class Meta:
        model = SizeChart
        fields = ['id', 'shop', 'name', 'chart_data', 'created_at', 'updated_at']
        read_only_fields = ['shop']
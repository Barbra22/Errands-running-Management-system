from rest_framework import serializers
from django.contrib.auth.models import User
from .models import Profile, Client, Runner, Errand, Payment, ErrandMessage, Rating


class UserSerializer(serializers.ModelSerializer):
    """
    Serializer for User model (read-only, for responses)
    """
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'first_name', 'last_name']
        read_only_fields = ['id']


class ProfileSerializer(serializers.ModelSerializer):
    """
    Serializer for Profile model
    """
    user = UserSerializer(read_only=True)
    
    class Meta:
        model = Profile
        fields = ['id', 'user', 'phone_number', 'is_client', 'is_runner']
        read_only_fields = ['id']


class ClientRegistrationSerializer(serializers.ModelSerializer):
    """
    Serializer for registering a new Client
    """
    username = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})
    email = serializers.EmailField(write_only=True)
    phone_number = serializers.CharField(write_only=True)
    location = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['username', 'password', 'email', 'phone_number', 'location']
    
    def create(self, validated_data):
        # Extract extra fields
        phone_number = validated_data.pop('phone_number')
        location = validated_data.pop('location')
        
        # Create user
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password']
        )
        
        # Update profile (auto-created by signal)
        profile = user.profile
        profile.phone_number = phone_number
        profile.is_client = True
        profile.save()  # This triggers signal to create Client
        
        # Update client location
        client = Client.objects.get(profile=profile)
        client.location = location
        client.save()
        
        return user


class RunnerRegistrationSerializer(serializers.ModelSerializer):
    """
    Serializer for registering a new Runner
    """
    username = serializers.CharField(write_only=True)
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})
    email = serializers.EmailField(write_only=True)
    phone_number = serializers.CharField(write_only=True)
    
    class Meta:
        model = User
        fields = ['username', 'password', 'email', 'phone_number']
    
    def create(self, validated_data):
        # Extract phone number
        phone_number = validated_data.pop('phone_number')
        
        # Create user
        user = User.objects.create_user(
            username=validated_data['username'],
            email=validated_data['email'],
            password=validated_data['password']
        )
        
        # Update profile (auto-created by signal)
        profile = user.profile
        profile.phone_number = phone_number
        profile.is_runner = True
        profile.save()  # This triggers signal to create Runner
        
        return user


class LoginSerializer(serializers.Serializer):
    """
    Serializer for user login
    """
    username = serializers.CharField()
    password = serializers.CharField(style={'input_type': 'password'})


# =====================================================
# ERRAND SERIALIZERS
# =====================================================

class ClientSerializer(serializers.ModelSerializer):
    """
    Serializer for Client (for nested display)
    """
    username = serializers.CharField(source='profile.user.username', read_only=True)
    phone_number = serializers.CharField(source='profile.phone_number', read_only=True)
    
    class Meta:
        model = Client
        fields = ['id', 'username', 'phone_number', 'location']


class RunnerSerializer(serializers.ModelSerializer):
    """
    Serializer for Runner (for nested display)
    """
    username = serializers.CharField(source='profile.user.username', read_only=True)
    phone_number = serializers.CharField(source='profile.phone_number', read_only=True)
    
    class Meta:
        model = Runner
        fields = ['id', 'username', 'phone_number', 'rating', 'is_available']


class ErrandListSerializer(serializers.ModelSerializer):
    """
    Serializer for listing errands (lightweight)
    """
    client_username = serializers.CharField(source='client.profile.user.username', read_only=True)
    runner_username = serializers.CharField(source='runner.profile.user.username', read_only=True, allow_null=True)
    runner = RunnerSerializer(read_only=True, allow_null=True)
    
    class Meta:
        model = Errand
        fields = [
            'id', 'title', 'description', 'pickup_location', 'dropoff_location', 'offered_amount', 
            'status', 'created_at', 'completed_at', 'client_username', 'runner_username', 'runner'
        ]


class ErrandDetailSerializer(serializers.ModelSerializer):
    """
    Serializer for detailed errand view
    """
    client = ClientSerializer(read_only=True)
    runner = RunnerSerializer(read_only=True, allow_null=True)
    
    class Meta:
        model = Errand
        fields = [
            'id', 'client', 'runner', 'title', 'description', 'pickup_location', 'dropoff_location',
            'offered_amount', 'status', 'created_at', 'completed_at'
        ]


class ErrandCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a new errand
    """
    class Meta:
        model = Errand
        fields = ['title', 'description', 'pickup_location', 'dropoff_location', 'offered_amount']
        extra_kwargs = {
            'pickup_location': {'required': True, 'allow_blank': False},
            'dropoff_location': {'required': True, 'allow_blank': False},
        }
    
    def create(self, validated_data):
        # Get the client from the request user
        user = self.context['request'].user
        client = Client.objects.get(profile__user=user)
        
        # Create the errand
        errand = Errand.objects.create(
            client=client,
            **validated_data
        )
        return errand


class ErrandAcceptSerializer(serializers.Serializer):
    """
    Serializer for accepting an errand
    """
    errand_id = serializers.IntegerField()


class ErrandMessageSerializer(serializers.ModelSerializer):
    sender_username = serializers.CharField(source='sender.username', read_only=True)

    class Meta:
        model = ErrandMessage
        fields = ['id', 'errand', 'sender', 'sender_username', 'message', 'created_at']
        read_only_fields = ['id', 'sender', 'sender_username', 'created_at']


# =====================================================
# PAYMENT SERIALIZERS
# =====================================================

class PaymentSerializer(serializers.ModelSerializer):
    """
    Serializer for Payment details
    """
    errand_title = serializers.CharField(source='errand.title', read_only=True)
    client_username = serializers.CharField(source='client.profile.user.username', read_only=True)
    runner_username = serializers.CharField(source='runner.profile.user.username', read_only=True, allow_null=True)
    
    class Meta:
        model = Payment
        fields = [
            'id', 'errand', 'errand_title', 'client_username',
            'runner_username', 'total_amount', 'runner_amount', 'platform_commission',
            'payment_method', 'payment_status', 'mpesa_receipt_number',
            'mpesa_checkout_request_id', 'created_at', 'paid_at', 'released_at'
        ]
        read_only_fields = ['id', 'created_at']


class PaymentCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a payment
    """
    class Meta:
        model = Payment
        fields = ['errand', 'total_amount', 'payment_method']
    
    def validate_errand(self, value):
        """
        Check that the errand is completed
        """
        if value.status != 'completed':
            raise serializers.ValidationError(
                "Can only create payment for completed errands"
            )
        
        # Check if payment already exists
        if hasattr(value, 'payment'):
            raise serializers.ValidationError(
                "Payment already exists for this errand"
            )
        
        return value
    
    def create(self, validated_data):
        # Get the client from the request user
        user = self.context['request'].user
        client = Client.objects.get(profile__user=user)
        
        # Verify the errand belongs to this client
        errand = validated_data['errand']
        if errand.client != client:
            raise serializers.ValidationError(
                "You can only create payments for your own errands"
            )
        
        # Create the payment
        payment = Payment.objects.create(
            client=client,
            **validated_data
        )
        return payment


class PaymentUpdateSerializer(serializers.ModelSerializer):
    """
    Serializer for updating payment status
    """
    class Meta:
        model = Payment
        fields = ['payment_status', 'mpesa_receipt_number']
        
class RatingSerializer(serializers.ModelSerializer):
    """
    Serializer for displaying rating details
    """
    runner_username = serializers.CharField(source='runner.profile.user.username', read_only=True)
    client_username = serializers.CharField(source='client.profile.user.username', read_only=True)
    errand_title = serializers.CharField(source='errand.title', read_only=True)
    
    class Meta:
        model = Rating
        fields = [
            'id', 'errand', 'errand_title', 'runner', 'runner_username',
            'client', 'client_username', 'rating', 'review', 'created_at'
        ]
        read_only_fields = ['id', 'created_at']


class RatingCreateSerializer(serializers.ModelSerializer):
    """
    Serializer for creating a rating
    """
    class Meta:
        model = Rating
        fields = ['errand', 'rating', 'review']
    
    def validate_errand(self, value):
        """
        Validate that:
        - Errand is completed
        - User is the client who posted the errand
        - Rating doesn't already exist
        """
        request = self.context['request']
        
        # Check if errand is completed or already paid
        if value.status not in ['completed', 'paid']:
            raise serializers.ValidationError(
                "Can only rate completed or paid errands"
            )
        
        # Check if user is the client who posted the errand
        try:
            client = Client.objects.get(profile__user=request.user)
        except Client.DoesNotExist:
            raise serializers.ValidationError(
                "Only clients can create ratings"
            )
        
        if value.client != client:
            raise serializers.ValidationError(
                "You can only rate your own errands"
            )
        
        # Check if rating already exists
        if Rating.objects.filter(errand=value, client=client).exists():
            raise serializers.ValidationError(
                "You have already rated this errand"
            )
        
        return value
    
    def create(self, validated_data):
        # Get client and runner from request
        user = self.context['request'].user
        client = Client.objects.get(profile__user=user)
        errand = validated_data['errand']
        runner = errand.runner
        
        # Create rating
        rating = Rating.objects.create(
            client=client,
            runner=runner,
            **validated_data
        )
        
        return rating


class RunnerRatingSummarySerializer(serializers.ModelSerializer):
    """
    Serializer for runner with rating summary
    """
    username = serializers.CharField(source='profile.user.username', read_only=True)
    total_ratings = serializers.SerializerMethodField()
    recent_reviews = serializers.SerializerMethodField()
    
    class Meta:
        model = Runner
        fields = ['id', 'username', 'rating', 'total_ratings', 'recent_reviews']
    
    def get_total_ratings(self, obj):
        return obj.rating_set.count()
    
    def get_recent_reviews(self, obj):
        recent = obj.rating_set.order_by('-created_at')[:3]
        return RatingSerializer(recent, many=True).data

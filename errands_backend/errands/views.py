from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.authtoken.models import Token
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.conf import settings
from django.http import HttpResponse
from .mpesa import MPesaClient
from decimal import Decimal
from datetime import timedelta, datetime
from django.utils import timezone
from django.db.models import Q, Sum
import csv

from .models import Client, Runner, Errand, Payment, ErrandMessage, Rating, AdminAuditLog
from .serializers import (
    ClientRegistrationSerializer,
    RunnerRegistrationSerializer,
    LoginSerializer,
    UserSerializer,
    ProfileSerializer,
    ErrandListSerializer,
    ErrandDetailSerializer,
    ErrandCreateSerializer,
    ErrandMessageSerializer,
    PaymentSerializer,
    PaymentCreateSerializer,
    PaymentUpdateSerializer,
    RatingSerializer,
    RatingCreateSerializer,
    RunnerRatingSummarySerializer
)


def normalize_mpesa_phone(phone_number):
    """
    Normalize Kenyan M-Pesa numbers to 2547XXXXXXXX / 2541XXXXXXXX format.
    """
    raw = str(phone_number or '').strip()
    digits = ''.join(ch for ch in raw if ch.isdigit())

    if digits.startswith('254') and len(digits) == 12:
        normalized = digits
    elif digits.startswith('2540') and len(digits) == 13:
        normalized = '254' + digits[4:]
    elif digits.startswith('0') and len(digits) == 10:
        normalized = '254' + digits[1:]
    elif len(digits) == 9 and digits[0] in {'7', '1'}:
        normalized = '254' + digits
    else:
        raise ValueError('Invalid M-Pesa phone number format. Use 07XXXXXXXX, 01XXXXXXXX, 2547XXXXXXXX, or 2541XXXXXXXX')

    if normalized[3] not in {'7', '1'}:
        raise ValueError('Phone number should start with 7 or 1')
    return normalized


def ensure_admin(user):
    """Return True only for active staff users."""
    return bool(user and user.is_authenticated and user.is_active and user.is_staff)


@api_view(['POST'])
@permission_classes([AllowAny])
def register_client(request):
    """
    Register a new client user.
    
    Expected JSON:
    {
        "username": "john_doe",
        "password": "securepass123",
        "email": "john@example.com",
        "phone_number": "+254712345678",
        "location": "Nairobi, Kenya"
    }
    """
    serializer = ClientRegistrationSerializer(data=request.data)
    
    if serializer.is_valid():
        user = serializer.save()
        token, created = Token.objects.get_or_create(user=user)
        return Response({
            'message': 'Client registered successfully',
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': ['client']
            },
            'token': token.key
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([AllowAny])
def register_runner(request):
    """
    Register a new runner user.
    
    Expected JSON:
    {
        "username": "jane_runner",
        "password": "securepass123",
        "email": "jane@example.com",
        "phone_number": "+254798765432"
    }
    """
    serializer = RunnerRegistrationSerializer(data=request.data)
    
    if serializer.is_valid():
        user = serializer.save()
        token, created = Token.objects.get_or_create(user=user)
        return Response({
            'message': 'Runner registered successfully',
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'role': ['runner']
            },
            'token': token.key
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([AllowAny])
def user_login(request):
    """
    Login user and create session.
    
    Expected JSON:
    {
        "username": "john_doe",
        "password": "securepass123"
    }
    """
    serializer = LoginSerializer(data=request.data)
    
    if serializer.is_valid():
        username = serializer.validated_data['username']
        password = serializer.validated_data['password']
        
        user = authenticate(request, username=username, password=password)
        
        if user is not None:
            login(request, user)
            token, created = Token.objects.get_or_create(user=user)
            
            # Get user role - fallback to client if no role assigned
            try:
                profile = user.profile
                role = []
                if user.is_staff:
                    role.append('admin')
                if profile.is_client:
                    role.append('client')
                if profile.is_runner:
                    role.append('runner')
                if not role:  # Fallback if no role set
                    role = ['admin'] if user.is_staff else ['client']
            except:
                role = ['admin'] if user.is_staff else ['client']
            
            return Response({
                'message': 'Login successful',
                'user': {
                    'id': user.id,
                    'username': user.username,
                    'email': user.email,
                    'role': role
                },
                'token': token.key
            }, status=status.HTTP_200_OK)
        else:
            return Response({
                'error': 'Invalid credentials'
            }, status=status.HTTP_401_UNAUTHORIZED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def user_logout(request):
    """
    Logout current user.
    """
    logout(request)
    return Response({
        'message': 'Logout successful'
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def current_user(request):
    """
    Get current authenticated user info.
    """
    user = request.user
    try:
        profile = user.profile
        phone_number = profile.phone_number
        is_client = profile.is_client
        is_runner = profile.is_runner
    except Exception:
        profile = None
        phone_number = ''
        is_client = False
        is_runner = False

    role = []
    if user.is_staff:
        role.append('admin')
    if is_client:
        role.append('client')
    if is_runner:
        role.append('runner')
    
    return Response({
        'id': user.id,
        'username': user.username,
        'first_name': user.first_name,
        'last_name': user.last_name,
        'email': user.email,
        'phone_number': phone_number,
        'role': role,
        'is_client': is_client,
        'is_runner': is_runner
    }, status=status.HTTP_200_OK)


# =====================================================
# ERRAND ENDPOINTS
# =====================================================

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_errand(request):
    """
    Create a new errand (Client only).
    
    Expected JSON:
    {
        "title": "Deliver package to Westlands",
        "description": "Pick up from my office and deliver to client",
        "offered_amount": 500.00
    }
    """
    # Check if user is a client
    try:
        client = Client.objects.get(profile__user=request.user)
    except Client.DoesNotExist:
        return Response({
            'error': 'Only clients can create errands'
        }, status=status.HTTP_403_FORBIDDEN)
    
    serializer = ErrandCreateSerializer(data=request.data, context={'request': request})
    
    if serializer.is_valid():
        errand = serializer.save()
        detail_serializer = ErrandDetailSerializer(errand)
        return Response({
            'message': 'Errand created successfully',
            'errand': detail_serializer.data
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_errands(request):
    """
    Get errands related to the current user.  Clients see errands they
    posted, runners see errands they have been assigned.
    """
    user = request.user

    errands = None

    # client case
    try:
        client = Client.objects.get(profile__user=user)
        errands = Errand.objects.filter(client=client)
    except Client.DoesNotExist:
        pass

    # runner case (only if we didn't already find a client)
    if errands is None:
        try:
            runner = Runner.objects.get(profile__user=user)
            errands = Errand.objects.filter(runner=runner)
        except Runner.DoesNotExist:
            pass

    if errands is None:
        return Response({
            'error': 'Only clients or runners can view their errands'
        }, status=status.HTTP_403_FORBIDDEN)

    errands = errands.order_by('-created_at')
    serializer = ErrandListSerializer(errands, many=True)

    return Response({
        'count': errands.count(),
        'errands': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def available_errands(request):
    """
    Get all available errands (pending status, no runner assigned).
    Runners use this to see errands they can accept.
    """
    # Get all pending errands without a runner
    errands = Errand.objects.filter(
        status='pending',
        runner__isnull=True
    ).select_related('client__profile__user').order_by('-created_at')

    # Return detailed objects so front-end has nested client info
    serializer = ErrandDetailSerializer(errands, many=True)

    return Response({
        'count': errands.count(),
        'errands': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def accept_errand(request, errand_id):
    """
    Accept an errand (Runner only).
    
    URL: /api/errands/accept/<errand_id>/
    """
    try:
        runner = Runner.objects.get(profile__user=request.user)
    except Runner.DoesNotExist:
        return Response({
            'error': 'Only runners can accept errands'
        }, status=status.HTTP_403_FORBIDDEN)
    
    try:
        errand = Errand.objects.get(id=errand_id)
    except Errand.DoesNotExist:
        return Response({
            'error': 'Errand not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    # Check if errand is available
    if errand.status != 'pending':
        return Response({
            'error': 'Errand is not available'
        }, status=status.HTTP_400_BAD_REQUEST)
    
    if errand.runner is not None:
        return Response({
            'error': 'Errand already accepted by another runner'
        }, status=status.HTTP_400_BAD_REQUEST)
    
    # Accept the errand
    errand.runner = runner
    errand.status = 'assigned'
    errand.save()
    
    serializer = ErrandDetailSerializer(errand)
    
    return Response({
        'message': 'Errand accepted successfully',
        'errand': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def complete_errand(request, errand_id):
    """
    Mark errand as completed (Runner only).
    
    URL: /api/errands/complete/<errand_id>/
    """
    try:
        runner = Runner.objects.get(profile__user=request.user)
    except Runner.DoesNotExist:
        return Response({
            'error': 'Only runners can complete errands'
        }, status=status.HTTP_403_FORBIDDEN)
    
    try:
        errand = Errand.objects.get(id=errand_id)
    except Errand.DoesNotExist:
        return Response({
            'error': 'Errand not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    # Check if this runner owns the errand
    if errand.runner != runner:
        return Response({
            'error': 'You can only complete your own errands'
        }, status=status.HTTP_403_FORBIDDEN)
    
    # Check if errand is in correct status
    if errand.status != 'assigned':
        return Response({
            'error': 'Errand cannot be completed in current status'
        }, status=status.HTTP_400_BAD_REQUEST)
    
    # Complete the errand
    from django.utils import timezone
    errand.status = 'completed'
    errand.completed_at = timezone.now()
    errand.save()
    
    serializer = ErrandDetailSerializer(errand)
    
    return Response({
        'message': 'Errand marked as completed',
        'errand': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def errand_detail(request, errand_id):
    """
    Get details of a specific errand.
    
    URL: /api/errands/<errand_id>/
    """
    try:
        errand = Errand.objects.get(id=errand_id)
    except Errand.DoesNotExist:
        return Response({
            'error': 'Errand not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    serializer = ErrandDetailSerializer(errand)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['GET', 'POST'])
@permission_classes([IsAuthenticated])
def errand_messages(request, errand_id):
    """
    In-app chat between a client and the assigned runner for an errand.
    """
    try:
        errand = Errand.objects.select_related('client__profile__user', 'runner__profile__user').get(id=errand_id)
    except Errand.DoesNotExist:
        return Response({'error': 'Errand not found'}, status=status.HTTP_404_NOT_FOUND)

    user_id = request.user.id
    client_user_id = errand.client.profile.user_id
    runner_user_id = errand.runner.profile.user_id if errand.runner else None
    if user_id not in {client_user_id, runner_user_id}:
        return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)

    if request.method == 'GET':
        messages = ErrandMessage.objects.filter(errand=errand).select_related('sender')
        serializer = ErrandMessageSerializer(messages, many=True)
        return Response({'count': len(serializer.data), 'messages': serializer.data}, status=status.HTTP_200_OK)

    message = (request.data.get('message') or '').strip()
    if not message:
        return Response({'error': 'Message cannot be empty'}, status=status.HTTP_400_BAD_REQUEST)
    if len(message) > 1000:
        return Response({'error': 'Message is too long'}, status=status.HTTP_400_BAD_REQUEST)

    item = ErrandMessage.objects.create(
        errand=errand,
        sender=request.user,
        message=message
    )
    serializer = ErrandMessageSerializer(item)
    return Response({'message': 'Sent', 'item': serializer.data}, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def all_errands(request):
    """
    Get all errands with optional filtering.
    
    Query params:
    - status: pending, assigned, completed
    """
    errands = Errand.objects.all().order_by('-created_at')

    # Filter by status if provided
    status_filter = request.query_params.get('status', None)
    if status_filter:
        errands = errands.filter(status=status_filter)

    # Return detailed objects so front-end has client location and other fields
    serializer = ErrandDetailSerializer(errands, many=True)

    return Response({
        'count': errands.count(),
        'errands': serializer.data
    }, status=status.HTTP_200_OK)


# =====================================================
# PAYMENT ENDPOINTS
# =====================================================

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_payment(request):
    """
    Create a payment for a completed errand (Client only).
    
    Expected JSON:
    {
        "errand": 1,
        "amount": 500.00,
        "method": "mpesa"
    }
    
    Methods: mpesa, card, cash
    """
    try:
        client = Client.objects.get(profile__user=request.user)
    except Client.DoesNotExist:
        return Response({
            'error': 'Only clients can create payments'
        }, status=status.HTTP_403_FORBIDDEN)
    
    serializer = PaymentCreateSerializer(data=request.data, context={'request': request})
    
    if serializer.is_valid():
        payment = serializer.save()
        detail_serializer = PaymentSerializer(payment)
        return Response({
            'message': 'Payment created successfully',
            'payment': detail_serializer.data
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def payment_detail(request, payment_id):
    """
    Get details of a specific payment.
    
    URL: /api/payments/<payment_id>/
    """
    try:
        payment = Payment.objects.get(id=payment_id)
    except Payment.DoesNotExist:
        return Response({
            'error': 'Payment not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    serializer = PaymentSerializer(payment)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def update_payment_status(request, payment_id):
    """
    Update payment status (Client only - for their own payments).
    
    URL: /api/payments/update/<payment_id>/
    
    Expected JSON:
    {
        "status": "paid",
        "transaction_reference": "MPesa123456"
    }
    
    Status options: pending, paid, failed
    """
    try:
        client = Client.objects.get(profile__user=request.user)
    except Client.DoesNotExist:
        return Response({
            'error': 'Only clients can update payment status'
        }, status=status.HTTP_403_FORBIDDEN)
    
    try:
        payment = Payment.objects.get(id=payment_id)
    except Payment.DoesNotExist:
        return Response({
            'error': 'Payment not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    # Verify payment belongs to this client
    if payment.client != client:
        return Response({
            'error': 'You can only update your own payments'
        }, status=status.HTTP_403_FORBIDDEN)
    
    serializer = PaymentUpdateSerializer(payment, data=request.data, partial=True)
    
    if serializer.is_valid():
        serializer.save()
        detail_serializer = PaymentSerializer(payment)
        return Response({
            'message': 'Payment status updated successfully',
            'payment': detail_serializer.data
        }, status=status.HTTP_200_OK)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_payments(request):
    """
    Get all payments made by the current client.
    """
    try:
        client = Client.objects.get(profile__user=request.user)
    except Client.DoesNotExist:
        return Response({
            'error': 'Only clients can view their payments'
        }, status=status.HTTP_403_FORBIDDEN)
    
    payments = Payment.objects.filter(client=client).order_by('-created_at')
    serializer = PaymentSerializer(payments, many=True)
    
    # Calculate totals
    paid_qs = payments.filter(payment_status__in=['held', 'released'])
    total_paid = paid_qs.count()
    total_amount = sum(p.total_amount for p in paid_qs)
    
    return Response({
        'count': payments.count(),
        'total_paid': total_paid,
        'total_amount': str(total_amount),
        'payments': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_earnings(request):
    """
    Get all payments for errands completed by the current runner.
    """
    try:
        runner = Runner.objects.get(profile__user=request.user)
    except Runner.DoesNotExist:
        return Response({
            'error': 'Only runners can view their earnings'
        }, status=status.HTTP_403_FORBIDDEN)
    
    now = timezone.now()
    today = now.date()
    yesterday = today - timedelta(days=1)

    # Get all payment records linked to this runner
    payments = Payment.objects.filter(runner=runner).order_by('-created_at')
    
    serializer = PaymentSerializer(payments, many=True)
    
    # Completed deliveries (includes paid deliveries)
    completed_errands = Errand.objects.filter(
        runner=runner,
        status__in=['completed', 'paid']
    ).count()
    completed_today = Errand.objects.filter(
        runner=runner,
        status__in=['completed', 'paid'],
        completed_at__date=today
    ).count()
    completed_yesterday = Errand.objects.filter(
        runner=runner,
        status__in=['completed', 'paid'],
        completed_at__date=yesterday
    ).count()
    completed_change = completed_today - completed_yesterday

    # Earnings: runner earns from payments held/released
    paid_like_qs = payments.filter(payment_status__in=['held', 'released'])
    withdrawable_earnings = sum(
        (p.runner_amount for p in payments.filter(payment_status='held')),
        Decimal('0.00')
    )
    total_earnings = sum(p.runner_amount for p in paid_like_qs)
    pending_earnings = sum(p.runner_amount for p in payments.filter(payment_status='pending'))
    today_earnings = sum(p.runner_amount for p in paid_like_qs.filter(paid_at__date=today))
    yesterday_earnings = sum(p.runner_amount for p in paid_like_qs.filter(paid_at__date=yesterday))
    if yesterday_earnings > 0:
        earnings_change_pct = round(((today_earnings - yesterday_earnings) / yesterday_earnings) * 100, 1)
    elif today_earnings > 0:
        earnings_change_pct = 100.0
    else:
        earnings_change_pct = 0.0
    
    return Response({
        'count': payments.count(),
        'completed_errands': completed_errands,
        'completed_today': completed_today,
        'completed_yesterday': completed_yesterday,
        'completed_change': completed_change,
        'total_earnings': str(total_earnings),
        'today_earnings': str(today_earnings),
        'yesterday_earnings': str(yesterday_earnings),
        'earnings_change_pct': earnings_change_pct,
        'withdrawable_earnings': str(withdrawable_earnings),
        'pending_earnings': str(pending_earnings),
        'payments': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def all_payments(request):
    """
    Get all payments with optional filtering.
    
    Query params:
    - status: pending, paid, failed
    """
    payments = Payment.objects.all().order_by('-created_at')
    
    # Filter by status if provided
    status_filter = request.query_params.get('status', None)
    if status_filter:
        payments = payments.filter(status=status_filter)
    
    serializer = PaymentSerializer(payments, many=True)
    
    return Response({
        'count': payments.count(),
        'payments': serializer.data
    }, status=status.HTTP_200_OK)

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def create_rating(request):
    """
    Create a rating for a completed errand (Client only).
    
    Expected JSON:
    {
        "errand": 1,
        "rating": 5,
        "review": "Excellent service! Very professional and on time."
    }
    
    Rating: 1-5 stars (required)
    Review: Optional text feedback
    """
    try:
        client = Client.objects.get(profile__user=request.user)
    except Client.DoesNotExist:
        return Response({
            'error': 'Only clients can create ratings'
        }, status=status.HTTP_403_FORBIDDEN)
    
    serializer = RatingCreateSerializer(data=request.data, context={'request': request})
    
    if serializer.is_valid():
        rating = serializer.save()
        detail_serializer = RatingSerializer(rating)
        return Response({
            'message': 'Rating created successfully',
            'rating': detail_serializer.data
        }, status=status.HTTP_201_CREATED)
    
    return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def runner_ratings(request, runner_id):
    """
    Get all ratings for a specific runner.
    
    URL: /api/v1/ratings/runner/<runner_id>/
    """
    try:
        runner = Runner.objects.get(id=runner_id)
    except Runner.DoesNotExist:
        return Response({
            'error': 'Runner not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    ratings = Rating.objects.filter(runner=runner).order_by('-created_at')
    
    # Calculate rating distribution
    rating_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for r in ratings:
        rating_counts[r.rating] += 1
    
    serializer = RatingSerializer(ratings, many=True)
    
    return Response({
        'runner': {
            'id': runner.id,
            'username': runner.profile.user.username,
            'average_rating': runner.rating,
            'total_ratings': ratings.count()
        },
        'rating_distribution': rating_counts,
        'ratings': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_ratings_given(request):
    """
    Get all ratings given by the current client.
    """
    try:
        client = Client.objects.get(profile__user=request.user)
    except Client.DoesNotExist:
        return Response({
            'error': 'Only clients can view their given ratings'
        }, status=status.HTTP_403_FORBIDDEN)
    
    ratings = Rating.objects.filter(client=client).order_by('-created_at')
    serializer = RatingSerializer(ratings, many=True)
    
    return Response({
        'count': ratings.count(),
        'ratings': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def my_ratings_received(request):
    """
    Get all ratings received by the current runner.
    """
    try:
        runner = Runner.objects.get(profile__user=request.user)
    except Runner.DoesNotExist:
        return Response({
            'error': 'Only runners can view their received ratings'
        }, status=status.HTTP_403_FORBIDDEN)
    
    now = timezone.now()
    week_start = now - timedelta(days=7)
    prev_week_start = now - timedelta(days=14)
    ratings = Rating.objects.filter(runner=runner).order_by('-created_at')
    
    # Calculate rating distribution
    rating_counts = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    for r in ratings:
        rating_counts[r.rating] += 1
    
    serializer = RatingSerializer(ratings, many=True)

    recent_ratings = ratings.filter(created_at__gte=week_start)
    previous_ratings = ratings.filter(created_at__gte=prev_week_start, created_at__lt=week_start)
    recent_avg = (sum(r.rating for r in recent_ratings) / recent_ratings.count()) if recent_ratings.exists() else runner.rating
    previous_avg = (sum(r.rating for r in previous_ratings) / previous_ratings.count()) if previous_ratings.exists() else recent_avg
    rating_change_from_last_week = round(recent_avg - previous_avg, 2)
    
    return Response({
        'average_rating': runner.rating,
        'rating_change_from_last_week': rating_change_from_last_week,
        'total_ratings': ratings.count(),
        'rating_distribution': rating_counts,
        'ratings': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def top_runners(request):
    """
    Get top-rated runners.
    
    Query params:
    - limit: Number of runners to return (default: 10)
    """
    limit = int(request.query_params.get('limit', 10))
    
    # Get runners with at least 1 rating, ordered by rating
    runners = Runner.objects.filter(
        rating__gt=0
    ).order_by('-rating')[:limit]
    
    serializer = RunnerRatingSummarySerializer(runners, many=True)
    
    return Response({
        'count': runners.count(),
        'runners': serializer.data
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def rating_detail(request, rating_id):
    """
    Get details of a specific rating.
    
    URL: /api/v1/ratings/<rating_id>/
    """
    try:
        rating = Rating.objects.get(id=rating_id)
    except Rating.DoesNotExist:
        return Response({
            'error': 'Rating not found'
        }, status=status.HTTP_404_NOT_FOUND)
    
    serializer = RatingSerializer(rating)
    return Response(serializer.data, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def initiate_payment(request, errand_id):
    """
    Client initiates payment after runner completes errand
    Triggers STK Push to client's phone
    """
    try:
        errand = Errand.objects.get(id=errand_id)
        
        # Verify client owns this errand
        client = Client.objects.get(profile__user=request.user)
        if errand.client != client:
            return Response({'error': 'Unauthorized'}, status=status.HTTP_403_FORBIDDEN)
        
        # Avoid duplicate charges for the same completed errand.
        existing_payment = Payment.objects.filter(errand=errand).order_by('-created_at').first()
        if existing_payment:
            if existing_payment.payment_status in {'held', 'released'}:
                if errand.status != 'paid':
                    errand.status = 'paid'
                    errand.save(update_fields=['status'])
                return Response({
                    'message': 'Payment already completed for this errand.',
                    'payment_id': existing_payment.id,
                    'status': existing_payment.payment_status,
                }, status=status.HTTP_200_OK)

            if existing_payment.payment_status == 'pending':
                # If the pending payment is older than 2 minutes, the STK prompt
                # has expired — mark it failed and let a new one be created.
                age = timezone.now() - existing_payment.created_at
                if age > timedelta(minutes=2):
                    existing_payment.payment_status = 'failed'
                    existing_payment.save(update_fields=['payment_status'])
                else:
                    return Response({
                        'message': 'Payment already initiated. Check your phone for M-Pesa prompt.',
                        'payment_id': existing_payment.id,
                        'checkout_request_id': existing_payment.mpesa_checkout_request_id,
                        'status': existing_payment.payment_status,
                    }, status=status.HTTP_200_OK)

            # Allow retry if previous payment failed
            if existing_payment.payment_status == 'failed':
                pass  # fall through to create a new payment

        # Check errand is completed
        if errand.status != 'completed':
            return Response({'error': 'Errand must be completed before payment'}, status=status.HTTP_400_BAD_REQUEST)

        # Get phone number
        phone_number = request.data.get('phone_number')
        if not phone_number:
            return Response({'error': 'Phone number required'}, status=status.HTTP_400_BAD_REQUEST)

        # Format phone number
        try:
            phone_number = normalize_mpesa_phone(phone_number)
        except ValueError as exc:
            return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        total_amount = errand.offered_amount
        runner_amount = total_amount * Decimal('0.80')
        platform_commission = total_amount * Decimal('0.20')

        # Create payment record with all required non-null amount fields
        payment = Payment.objects.create(
            errand=errand,
            client=client,
            runner=errand.runner,
            total_amount=total_amount,
            runner_amount=runner_amount,
            platform_commission=platform_commission,
            mpesa_phone_number=phone_number,
            payment_method='mpesa',
            payment_status='pending'
        )
        
        # Initiate M-Pesa STK Push
        mpesa = MPesaClient()
        # In sandbox mode, use 1 KSH (minimum) to avoid insufficient-funds errors
        stk_amount = 1 if getattr(settings, 'MPESA_SANDBOX', False) else payment.total_amount
        response = mpesa.stk_push(
            phone_number=phone_number,
            amount=stk_amount,
            account_reference=f"Errand{errand.id}",
            transaction_desc="TaskBuddy Pay"
        )
        
        if 'CheckoutRequestID' in response:
            payment.mpesa_checkout_request_id = response['CheckoutRequestID']
            payment.save()
            
            return Response({
                'message': 'Payment initiated. Check your phone for M-Pesa prompt',
                'checkout_request_id': response['CheckoutRequestID'],
                'payment_id': payment.id,
                'status': payment.payment_status,
                'total_amount': float(payment.total_amount),
                'runner_amount': float(payment.runner_amount),
                'platform_commission': float(payment.platform_commission)
            }, status=status.HTTP_200_OK)
        else:
            payment.payment_status = 'failed'
            payment.save()
            return Response({
                'error': 'Failed to initiate M-Pesa payment',
                'details': response
            }, status=status.HTTP_400_BAD_REQUEST)
            
    except Errand.DoesNotExist:
        return Response({'error': 'Errand not found'}, status=status.HTTP_404_NOT_FOUND)
    except Exception as e:
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
def mpesa_callback(request):
    """
    M-Pesa calls this endpoint after payment
    """
    try:
        data = request.data
        
        result_code = data['Body']['stkCallback']['ResultCode']
        checkout_request_id = data['Body']['stkCallback']['CheckoutRequestID']
        
        payment = Payment.objects.get(mpesa_checkout_request_id=checkout_request_id)
        
        simulate_timeout_success = (
            getattr(settings, 'MPESA_SANDBOX', False)
            and getattr(settings, 'MPESA_SIMULATE_SUCCESS_ON_TIMEOUT', False)
            and str(result_code) != '0'  # any non-success code in sandbox
        )

        if result_code == 0 or simulate_timeout_success:
            # Payment successful
            callback_metadata = data['Body']['stkCallback'].get('CallbackMetadata', {}).get('Item', [])
            
            for item in callback_metadata:
                if item['Name'] == 'MpesaReceiptNumber':
                    payment.mpesa_receipt_number = item['Value']
                    break
            
            payment.hold_in_escrow()
            payment.errand.status = 'paid'
            payment.errand.save()
            
            if simulate_timeout_success:
                return Response({'message': 'Payment simulated as successful in sandbox timeout mode'}, status=status.HTTP_200_OK)
            return Response({'message': 'Payment received'}, status=status.HTTP_200_OK)
        else:
            payment.payment_status = 'failed'
            payment.save()
            return Response({'message': 'Payment failed'}, status=status.HTTP_200_OK)
            
    except Exception as e:
        print(f"Callback error: {e}")
        return Response({'error': str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def release_payment(request, payment_id):
    """
    Release payment to runner (admin/automated)
    """
    try:
        payment = Payment.objects.get(id=payment_id)
        
        if payment.payment_status != 'held':
            return Response({'error': 'Payment must be in escrow'}, status=status.HTTP_400_BAD_REQUEST)
        
        payment.release_to_runner()
        
        return Response({
            'message': 'Payment released to runner',
            'runner_amount': float(payment.runner_amount),
            'platform_commission': float(payment.platform_commission)
        }, status=status.HTTP_200_OK)
        
    except Payment.DoesNotExist:
        return Response({'error': 'Payment not found'}, status=status.HTTP_404_NOT_FOUND)


# =====================================================
# ADMIN ENDPOINTS
# =====================================================

def admin_pagination(request, default_size=25, max_size=200):
    """Parse admin list pagination from query params."""
    try:
        page = int(request.query_params.get('page', 1))
    except (TypeError, ValueError):
        page = 1
    try:
        page_size = int(request.query_params.get('page_size', default_size))
    except (TypeError, ValueError):
        page_size = default_size

    page = max(1, page)
    page_size = max(1, min(max_size, page_size))
    return page, page_size


def paginate_queryset(queryset, page, page_size):
    total = queryset.count()
    start = (page - 1) * page_size
    end = start + page_size
    items = queryset[start:end]
    total_pages = (total + page_size - 1) // page_size if total else 0
    return items, total, total_pages


def log_admin_action(admin_user, action_type, target_type, target_id=None, before_data=None, after_data=None, notes=''):
    AdminAuditLog.objects.create(
        admin_user=admin_user,
        action_type=action_type,
        target_type=target_type,
        target_id=target_id,
        before_data=before_data,
        after_data=after_data,
        notes=notes,
    )


def parse_admin_date_range(request):
    """Parse optional start_date/end_date query params in YYYY-MM-DD format."""
    start_date_raw = request.query_params.get('start_date', '').strip()
    end_date_raw = request.query_params.get('end_date', '').strip()

    start_date = None
    end_date = None

    if start_date_raw:
        try:
            start_date = datetime.strptime(start_date_raw, '%Y-%m-%d').date()
        except ValueError:
            return None, None, Response({'error': 'Invalid start_date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)

    if end_date_raw:
        try:
            end_date = datetime.strptime(end_date_raw, '%Y-%m-%d').date()
        except ValueError:
            return None, None, Response({'error': 'Invalid end_date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)

    if start_date and end_date and start_date > end_date:
        return None, None, Response({'error': 'start_date cannot be later than end_date'}, status=status.HTTP_400_BAD_REQUEST)

    return start_date, end_date, None


def apply_date_range_filter(queryset, field_name, start_date, end_date):
    """Apply date range filter to queryset using a DateTimeField name."""
    if start_date:
        queryset = queryset.filter(**{f'{field_name}__date__gte': start_date})
    if end_date:
        queryset = queryset.filter(**{f'{field_name}__date__lte': end_date})
    return queryset

@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_overview(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    start_date, end_date, date_error = parse_admin_date_range(request)
    if date_error:
        return date_error

    users_qs = User.objects.all()
    clients_qs = Client.objects.all()
    runners_qs = Runner.objects.all()

    errands_qs = Errand.objects.all()
    payments_qs = Payment.objects.all()

    if start_date or end_date:
        users_qs = apply_date_range_filter(users_qs, 'date_joined', start_date, end_date)
        clients_qs = clients_qs.filter(profile__user__in=users_qs)
        runners_qs = runners_qs.filter(profile__user__in=users_qs)
        errands_qs = apply_date_range_filter(errands_qs, 'created_at', start_date, end_date)
        payments_qs = apply_date_range_filter(payments_qs, 'created_at', start_date, end_date)

    total_users = users_qs.count()
    total_clients = clients_qs.count()
    total_runners = runners_qs.count()

    total_errands = errands_qs.count()
    pending_errands = errands_qs.filter(status='pending').count()
    assigned_errands = errands_qs.filter(status='assigned').count()
    completed_errands = errands_qs.filter(status='completed').count()
    paid_errands = errands_qs.filter(status='paid').count()

    total_payments = payments_qs.count()
    pending_payments = payments_qs.filter(payment_status='pending').count()
    held_payments = payments_qs.filter(payment_status='held').count()
    released_payments = payments_qs.filter(payment_status='released').count()
    failed_payments = payments_qs.filter(payment_status='failed').count()

    escrow_total = payments_qs.filter(payment_status='held').aggregate(total=Sum('runner_amount')).get('total') or Decimal('0.00')
    released_total = payments_qs.filter(payment_status='released').aggregate(total=Sum('runner_amount')).get('total') or Decimal('0.00')
    platform_total = payments_qs.filter(payment_status__in=['held', 'released']).aggregate(total=Sum('platform_commission')).get('total') or Decimal('0.00')

    return Response({
        'users': {
            'total': total_users,
            'clients': total_clients,
            'runners': total_runners,
            'staff': User.objects.filter(is_staff=True).count(),
        },
        'errands': {
            'total': total_errands,
            'pending': pending_errands,
            'assigned': assigned_errands,
            'completed': completed_errands,
            'paid': paid_errands,
        },
        'payments': {
            'total': total_payments,
            'pending': pending_payments,
            'held': held_payments,
            'released': released_payments,
            'failed': failed_payments,
            'escrow_total': str(escrow_total),
            'released_total': str(released_total),
            'platform_commission_total': str(platform_total),
        },
        'range': {
            'start_date': start_date.isoformat() if start_date else None,
            'end_date': end_date.isoformat() if end_date else None,
            'is_filtered': bool(start_date or end_date),
        },
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_users(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    role = request.query_params.get('role', '').strip().lower()
    is_active_raw = request.query_params.get('is_active', '').strip().lower()
    q = request.query_params.get('q', '').strip()
    page, page_size = admin_pagination(request)
    start_date, end_date, date_error = parse_admin_date_range(request)
    if date_error:
        return date_error

    users = User.objects.select_related('profile').all().order_by('-date_joined')
    if role == 'client':
        users = users.filter(profile__is_client=True)
    elif role == 'runner':
        users = users.filter(profile__is_runner=True)
    elif role == 'admin':
        users = users.filter(is_staff=True)

    if is_active_raw in {'true', 'false'}:
        users = users.filter(is_active=(is_active_raw == 'true'))

    if q:
        users = users.filter(
            Q(username__icontains=q)
            | Q(email__icontains=q)
            | Q(profile__phone_number__icontains=q)
        )
    users = apply_date_range_filter(users, 'date_joined', start_date, end_date)

    user_page, total, total_pages = paginate_queryset(users, page, page_size)

    payload = []
    for user in user_page:
        try:
            profile = user.profile
        except Exception:
            profile = None
        roles = []
        if user.is_staff:
            roles.append('admin')
        if profile and profile.is_client:
            roles.append('client')
        if profile and profile.is_runner:
            roles.append('runner')
        if not roles:
            roles.append('user')

        payload.append({
            'id': user.id,
            'username': user.username,
            'email': user.email,
            'is_active': user.is_active,
            'is_staff': user.is_staff,
            'phone_number': profile.phone_number if profile else '',
            'roles': roles,
            'date_joined': user.date_joined,
            'last_login': user.last_login,
        })

    return Response({
        'count': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'users': payload,
    }, status=status.HTTP_200_OK)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def admin_update_user_status(request, user_id):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    try:
        user = User.objects.get(id=user_id)
    except User.DoesNotExist:
        return Response({'error': 'User not found'}, status=status.HTTP_404_NOT_FOUND)

    if user.id == request.user.id:
        return Response({'error': 'You cannot change your own status'}, status=status.HTTP_400_BAD_REQUEST)

    action = str(request.data.get('action', '')).strip().lower()
    if action not in {'activate', 'suspend'}:
        return Response({'error': 'Action must be activate or suspend'}, status=status.HTTP_400_BAD_REQUEST)

    before = {
        'is_active': user.is_active,
    }
    user.is_active = (action == 'activate')
    user.save(update_fields=['is_active'])
    after = {
        'is_active': user.is_active,
    }
    log_admin_action(
        admin_user=request.user,
        action_type=f'user_{action}',
        target_type='user',
        target_id=user.id,
        before_data=before,
        after_data=after,
    )

    return Response({
        'message': f'User {action}d successfully',
        'user_id': user.id,
        'is_active': user.is_active,
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_errands(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    status_filter = request.query_params.get('status', '').strip().lower()
    q = request.query_params.get('q', '').strip()
    page, page_size = admin_pagination(request)
    start_date, end_date, date_error = parse_admin_date_range(request)
    if date_error:
        return date_error

    errands = Errand.objects.select_related('client__profile__user', 'runner__profile__user').all().order_by('-created_at')
    if status_filter:
        errands = errands.filter(status=status_filter)
    if q:
        errands = errands.filter(
            Q(title__icontains=q)
            | Q(description__icontains=q)
            | Q(client__profile__user__username__icontains=q)
            | Q(runner__profile__user__username__icontains=q)
        )
    errands = apply_date_range_filter(errands, 'created_at', start_date, end_date)

    errand_page, total, total_pages = paginate_queryset(errands, page, page_size)

    payload = []
    for errand in errand_page:
        payload.append({
            'id': errand.id,
            'title': errand.title,
            'description': errand.description,
            'status': errand.status,
            'offered_amount': str(errand.offered_amount),
            'pickup_location': errand.pickup_location,
            'dropoff_location': errand.dropoff_location,
            'client_username': errand.client.profile.user.username,
            'runner_username': errand.runner.profile.user.username if errand.runner else None,
            'created_at': errand.created_at,
            'completed_at': errand.completed_at,
        })

    return Response({
        'count': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'errands': payload,
    }, status=status.HTTP_200_OK)


@api_view(['PATCH'])
@permission_classes([IsAuthenticated])
def admin_update_errand_status(request, errand_id):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    try:
        errand = Errand.objects.get(id=errand_id)
    except Errand.DoesNotExist:
        return Response({'error': 'Errand not found'}, status=status.HTTP_404_NOT_FOUND)

    new_status = str(request.data.get('status', '')).strip().lower()
    allowed = {'pending', 'assigned', 'completed', 'paid'}
    if new_status not in allowed:
        return Response({'error': 'Invalid status value'}, status=status.HTTP_400_BAD_REQUEST)

    before = {
        'status': errand.status,
        'completed_at': errand.completed_at.isoformat() if errand.completed_at else None,
    }
    errand.status = new_status
    if new_status == 'completed' and not errand.completed_at:
        errand.completed_at = timezone.now()
        errand.save(update_fields=['status', 'completed_at'])
    else:
        errand.save(update_fields=['status'])

    after = {
        'status': errand.status,
        'completed_at': errand.completed_at.isoformat() if errand.completed_at else None,
    }
    log_admin_action(
        admin_user=request.user,
        action_type='errand_status_update',
        target_type='errand',
        target_id=errand.id,
        before_data=before,
        after_data=after,
    )

    return Response({
        'message': 'Errand status updated successfully',
        'errand_id': errand.id,
        'status': errand.status,
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_payments(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    status_filter = request.query_params.get('status', '').strip().lower()
    q = request.query_params.get('q', '').strip()
    page, page_size = admin_pagination(request)
    start_date, end_date, date_error = parse_admin_date_range(request)
    if date_error:
        return date_error

    payments = Payment.objects.select_related(
        'client__profile__user', 'runner__profile__user', 'errand'
    ).all().order_by('-created_at')

    if status_filter:
        payments = payments.filter(payment_status=status_filter)
    if q:
        payments = payments.filter(
            Q(errand__title__icontains=q)
            | Q(client__profile__user__username__icontains=q)
            | Q(runner__profile__user__username__icontains=q)
            | Q(mpesa_phone_number__icontains=q)
            | Q(mpesa_receipt_number__icontains=q)
        )
    payments = apply_date_range_filter(payments, 'created_at', start_date, end_date)

    payment_page, total, total_pages = paginate_queryset(payments, page, page_size)

    payload = []
    for p in payment_page:
        payload.append({
            'id': p.id,
            'errand_id': p.errand_id,
            'errand_title': p.errand.title,
            'client_username': p.client.profile.user.username,
            'runner_username': p.runner.profile.user.username if p.runner else None,
            'payment_status': p.payment_status,
            'payment_method': p.payment_method,
            'total_amount': str(p.total_amount),
            'runner_amount': str(p.runner_amount),
            'platform_commission': str(p.platform_commission),
            'mpesa_phone_number': p.mpesa_phone_number,
            'mpesa_receipt_number': p.mpesa_receipt_number,
            'created_at': p.created_at,
            'paid_at': p.paid_at,
            'released_at': p.released_at,
        })

    return Response({
        'count': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'payments': payload,
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_withdrawals(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    status_filter = request.query_params.get('status', '').strip().lower()
    q = request.query_params.get('q', '').strip()
    page, page_size = admin_pagination(request)
    start_date, end_date, date_error = parse_admin_date_range(request)
    if date_error:
        return date_error

    withdrawals = Payment.objects.select_related('runner__profile__user', 'errand').filter(
        payment_status__in=['held', 'released']
    ).order_by('-created_at')

    if status_filter in {'held', 'released'}:
        withdrawals = withdrawals.filter(payment_status=status_filter)
    if q:
        withdrawals = withdrawals.filter(
            Q(runner__profile__user__username__icontains=q)
            | Q(errand__title__icontains=q)
            | Q(mpesa_phone_number__icontains=q)
        )
    withdrawals = apply_date_range_filter(withdrawals, 'created_at', start_date, end_date)

    withdrawals_page, total, total_pages = paginate_queryset(withdrawals, page, page_size)

    payload = []
    for p in withdrawals_page:
        payload.append({
            'payment_id': p.id,
            'runner_username': p.runner.profile.user.username if p.runner else None,
            'errand_title': p.errand.title,
            'status': p.payment_status,
            'runner_amount': str(p.runner_amount),
            'phone_number': p.mpesa_phone_number,
            'created_at': p.created_at,
            'released_at': p.released_at,
        })

    return Response({
        'count': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'withdrawals': payload,
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_export_payments_csv(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    status_filter = request.query_params.get('status', '').strip().lower()
    q = request.query_params.get('q', '').strip()
    start_date = request.query_params.get('start_date', '').strip()
    end_date = request.query_params.get('end_date', '').strip()

    payments = Payment.objects.select_related(
        'client__profile__user', 'runner__profile__user', 'errand'
    ).all().order_by('-created_at')

    if status_filter:
        payments = payments.filter(payment_status=status_filter)
    if q:
        payments = payments.filter(
            Q(errand__title__icontains=q)
            | Q(client__profile__user__username__icontains=q)
            | Q(runner__profile__user__username__icontains=q)
            | Q(mpesa_phone_number__icontains=q)
            | Q(mpesa_receipt_number__icontains=q)
        )
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
            payments = payments.filter(created_at__date__gte=start_dt)
        except ValueError:
            return Response({'error': 'Invalid start_date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
            payments = payments.filter(created_at__date__lte=end_dt)
        except ValueError:
            return Response({'error': 'Invalid end_date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="admin_payments.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'payment_id', 'errand_id', 'errand_title', 'client', 'runner', 'status',
        'method', 'total_amount', 'runner_amount', 'platform_commission',
        'mpesa_phone', 'mpesa_receipt', 'created_at', 'paid_at', 'released_at'
    ])

    for p in payments:
        writer.writerow([
            p.id,
            p.errand_id,
            p.errand.title,
            p.client.profile.user.username,
            p.runner.profile.user.username if p.runner else '',
            p.payment_status,
            p.payment_method,
            p.total_amount,
            p.runner_amount,
            p.platform_commission,
            p.mpesa_phone_number,
            p.mpesa_receipt_number or '',
            p.created_at,
            p.paid_at or '',
            p.released_at or '',
        ])

    log_admin_action(
        admin_user=request.user,
        action_type='export_payments_csv',
        target_type='payment',
        notes=f'status={status_filter}, q={q}, start_date={start_date}, end_date={end_date}'
    )
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_export_withdrawals_csv(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    status_filter = request.query_params.get('status', '').strip().lower()
    q = request.query_params.get('q', '').strip()
    start_date = request.query_params.get('start_date', '').strip()
    end_date = request.query_params.get('end_date', '').strip()

    withdrawals = Payment.objects.select_related('runner__profile__user', 'errand').filter(
        payment_status__in=['held', 'released']
    ).order_by('-created_at')

    if status_filter in {'held', 'released'}:
        withdrawals = withdrawals.filter(payment_status=status_filter)
    if q:
        withdrawals = withdrawals.filter(
            Q(runner__profile__user__username__icontains=q)
            | Q(errand__title__icontains=q)
            | Q(mpesa_phone_number__icontains=q)
        )
    if start_date:
        try:
            start_dt = datetime.strptime(start_date, '%Y-%m-%d').date()
            withdrawals = withdrawals.filter(created_at__date__gte=start_dt)
        except ValueError:
            return Response({'error': 'Invalid start_date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)
    if end_date:
        try:
            end_dt = datetime.strptime(end_date, '%Y-%m-%d').date()
            withdrawals = withdrawals.filter(created_at__date__lte=end_dt)
        except ValueError:
            return Response({'error': 'Invalid end_date format. Use YYYY-MM-DD'}, status=status.HTTP_400_BAD_REQUEST)

    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="admin_withdrawals.csv"'
    writer = csv.writer(response)
    writer.writerow([
        'payment_id', 'runner', 'errand_title', 'status', 'runner_amount',
        'phone_number', 'created_at', 'released_at'
    ])

    for p in withdrawals:
        writer.writerow([
            p.id,
            p.runner.profile.user.username if p.runner else '',
            p.errand.title,
            p.payment_status,
            p.runner_amount,
            p.mpesa_phone_number,
            p.created_at,
            p.released_at or '',
        ])

    log_admin_action(
        admin_user=request.user,
        action_type='export_withdrawals_csv',
        target_type='payment',
        notes=f'status={status_filter}, q={q}, start_date={start_date}, end_date={end_date}'
    )
    return response


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def admin_audit_logs(request):
    if not ensure_admin(request.user):
        return Response({'error': 'Admin access required'}, status=status.HTTP_403_FORBIDDEN)

    q = request.query_params.get('q', '').strip()
    page, page_size = admin_pagination(request)
    start_date, end_date, date_error = parse_admin_date_range(request)
    if date_error:
        return date_error

    logs = AdminAuditLog.objects.select_related('admin_user').all().order_by('-created_at')
    if q:
        logs = logs.filter(
            Q(action_type__icontains=q)
            | Q(target_type__icontains=q)
            | Q(admin_user__username__icontains=q)
            | Q(notes__icontains=q)
        )
    logs = apply_date_range_filter(logs, 'created_at', start_date, end_date)

    log_page, total, total_pages = paginate_queryset(logs, page, page_size)
    payload = []
    for item in log_page:
        payload.append({
            'id': item.id,
            'admin_username': item.admin_user.username,
            'action_type': item.action_type,
            'target_type': item.target_type,
            'target_id': item.target_id,
            'before_data': item.before_data,
            'after_data': item.after_data,
            'notes': item.notes,
            'created_at': item.created_at,
        })

    return Response({
        'count': total,
        'page': page,
        'page_size': page_size,
        'total_pages': total_pages,
        'logs': payload,
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def withdraw_earnings(request):
    """
    Runner withdraws all held earnings to M-Pesa via B2C payout.
    """
    try:
        runner = Runner.objects.get(profile__user=request.user)
    except Runner.DoesNotExist:
        return Response({
            'error': 'Only runners can withdraw earnings'
        }, status=status.HTTP_403_FORBIDDEN)

    payout_phone = request.data.get('phone_number') or runner.profile.phone_number
    try:
        payout_phone = normalize_mpesa_phone(payout_phone)
    except ValueError as exc:
        return Response({'error': str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    held_payments = Payment.objects.filter(
        runner=runner,
        payment_status='held'
    ).order_by('created_at')

    if not held_payments.exists():
        return Response({
            'error': 'No withdrawable earnings. Complete and get paid errands first.'
        }, status=status.HTTP_400_BAD_REQUEST)

    total_amount = sum((p.runner_amount for p in held_payments), Decimal('0.00'))
    if total_amount <= 0:
        return Response({
            'error': 'Withdraw amount must be greater than zero'
        }, status=status.HTTP_400_BAD_REQUEST)

    mpesa = MPesaClient()
    payout_response = mpesa.b2c_payment(
        phone_number=payout_phone,
        amount=total_amount,
        remarks=f'Runner {runner.profile.user.username} withdrawal',
        occasion='Errands payout'
    )

    response_code = str(payout_response.get('ResponseCode', ''))
    if response_code != '0':
        reason = (
            payout_response.get('error')
            or payout_response.get('ResponseDescription')
            or payout_response.get('errorMessage')
            or 'Payout request was not accepted by M-Pesa'
        )
        return Response({
            'error': reason,
            'details': payout_response
        }, status=status.HTTP_400_BAD_REQUEST)

    for payment in held_payments:
        payment.release_to_runner()

    return Response({
        'message': 'Withdrawal initiated successfully',
        'phone_number': payout_phone,
        'released_payments': held_payments.count(),
        'withdrawn_amount': str(total_amount),
        'mpesa': {
            'conversation_id': payout_response.get('ConversationID'),
            'originator_conversation_id': payout_response.get('OriginatorConversationID'),
            'response_description': payout_response.get('ResponseDescription'),
            'simulated': bool(payout_response.get('simulated', False)),
        }
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
def mpesa_b2c_result(request):
    """
    B2C result callback endpoint (required by Daraja B2C API).
    """
    print('B2C result callback:', request.data)
    return Response({
        'ResultCode': 0,
        'ResultDesc': 'Accepted'
    }, status=status.HTTP_200_OK)


@api_view(['POST'])
def mpesa_b2c_timeout(request):
    """
    B2C timeout callback endpoint (required by Daraja B2C API).
    """
    print('B2C timeout callback:', request.data)
    return Response({
        'ResultCode': 0,
        'ResultDesc': 'Accepted'
    }, status=status.HTTP_200_OK)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def check_payment_status(request, payment_id):
    """
    Check payment status
    """
    try:
        payment = Payment.objects.get(id=payment_id)
        status_message = ''

        # Fallback: if callback did not arrive, query Daraja directly.
        # This lets frontend polling resolve to held/failed instead of hanging in pending.
        if payment.payment_status == 'pending' and payment.mpesa_checkout_request_id:
            payment_age = timezone.now() - payment.created_at
            simulate_timeout_success = (
                getattr(settings, 'MPESA_SANDBOX', False)
                and getattr(settings, 'MPESA_SIMULATE_SUCCESS_ON_TIMEOUT', False)
            )

            # Don't query Daraja in first 10 seconds — STK prompt still on screen
            if payment_age < timedelta(seconds=10):
                status_message = 'Waiting for you to enter your M-Pesa PIN...'
            else:
                mpesa = MPesaClient()
                query_response = mpesa.query_stk_status(payment.mpesa_checkout_request_id)
                result_code = str(query_response.get('ResultCode', ''))
                fault = query_response.get('fault', {}) if isinstance(query_response, dict) else {}
                # Check both faultstring and detail.errorcode for rate-limit indicator
                fault_text = str(fault.get('faultstring', ''))
                error_code = str(fault.get('detail', {}).get('errorcode', '')) if isinstance(fault.get('detail'), dict) else ''
                is_rate_limited = 'SpikeArrest' in fault_text or 'SpikeArrest' in error_code
                query_error = str(query_response.get('error', '')) if isinstance(query_response, dict) else ''

                if result_code == '0':
                    receipt = query_response.get('MpesaReceiptNumber')
                    if receipt:
                        payment.mpesa_receipt_number = receipt
                    payment.hold_in_escrow()
                    payment.errand.status = 'paid'
                    payment.errand.save()
                    status_message = 'Payment confirmed successfully.'
                elif simulate_timeout_success and result_code in {'1', '1032', '1037', '2001'}:
                    if payment_age >= timedelta(seconds=30):
                        payment.hold_in_escrow()
                        payment.errand.status = 'paid'
                        payment.errand.save()
                        status_message = 'Sandbox: payment simulated as successful for testing.'
                    else:
                        status_message = 'Waiting for M-Pesa confirmation... Check your phone for the prompt.'
                elif is_rate_limited:
                    status_message = 'M-Pesa status checks are temporarily rate-limited. Retrying shortly.'
                    if simulate_timeout_success and payment_age >= timedelta(seconds=30):
                        payment.hold_in_escrow()
                        payment.errand.status = 'paid'
                        payment.errand.save()
                        status_message = 'Payment confirmed (sandbox mode).'
                elif query_error:
                    status_message = 'Temporary M-Pesa status check issue. Retrying shortly.'
                    if simulate_timeout_success and payment_age >= timedelta(seconds=30):
                        payment.hold_in_escrow()
                        payment.errand.status = 'paid'
                        payment.errand.save()
                        status_message = 'Payment confirmed (sandbox mode).'
                elif result_code in {'1', '1032', '1037', '2001'}:
                    payment.payment_status = 'failed'
                    payment.save()
                    status_message = query_response.get('ResultDesc', 'Payment failed or timed out.')
                elif result_code:
                    status_message = query_response.get('ResultDesc', '')
                elif simulate_timeout_success and payment_age >= timedelta(seconds=45):
                    # Catch-all sandbox fallback: if no branch matched after 45s
                    payment.hold_in_escrow()
                    payment.errand.status = 'paid'
                    payment.errand.save()
                    status_message = 'Payment confirmed (sandbox fallback).'
        elif payment.payment_status == 'failed':
            status_message = 'Payment failed or timed out.'
        elif payment.payment_status == 'pending':
            status_message = 'Awaiting M-Pesa confirmation.'
        elif payment.payment_status == 'held':
            status_message = 'Payment received and held in escrow.'
        
        return Response({
            'payment_id': payment.id,
            'status': payment.payment_status,
            'message': status_message,
            'total_amount': float(payment.total_amount),
            'runner_amount': float(payment.runner_amount),
            'platform_commission': float(payment.platform_commission),
            'created_at': payment.created_at,
            'paid_at': payment.paid_at
        }, status=status.HTTP_200_OK)
        
    except Payment.DoesNotExist:
        return Response({'error': 'Payment not found'}, status=status.HTTP_404_NOT_FOUND)

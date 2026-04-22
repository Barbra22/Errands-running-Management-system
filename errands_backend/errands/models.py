from django.db import models
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from decimal import Decimal



# PROFILE (shared user information)

class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    phone_number = models.CharField(max_length=15,blank=True,default='')

    # Role flags
    is_client = models.BooleanField(default=False)
    is_runner = models.BooleanField(default=False)

    def __str__(self):
        return self.user.username



# CLIENT
class Client(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE)
    location = models.CharField(max_length=255)

    def __str__(self):
        return f"Client: {self.profile.user.username}"



# RUNNER

class Runner(models.Model):
    profile = models.OneToOneField(Profile, on_delete=models.CASCADE)
    is_available = models.BooleanField(default=True)
    rating = models.FloatField(default=0)

    def __str__(self):
        return f"Runner: {self.profile.user.username}"

    def update_rating(self):
        ratings_qs = self.ratings.all()
        if not ratings_qs.exists():
            self.rating = 0
        else:
            total = sum(r.rating for r in ratings_qs)
            self.rating = round(total / ratings_qs.count(), 2)
        self.save(update_fields=['rating'])



# ERRAND

class Errand(models.Model):
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    runner = models.ForeignKey(
        Runner,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )

    title = models.CharField(max_length=200)
    description = models.TextField()
    pickup_location = models.CharField(max_length=255, blank=True, default='')
    dropoff_location = models.CharField(max_length=255, blank=True, default='')

    # Amount client is willing to pay
    offered_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0.00,
        help_text="Amount the client is willing to pay for this errand"
    )

    status = models.CharField(
        max_length=20,
        choices=[
            ('pending', 'Pending'),
            ('assigned', 'Assigned'),
            ('completed', 'Completed'),
        ],
        default='pending'
    )

    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.title


# PAYMENT
class Payment(models.Model):
    PAYMENT_STATUS_CHOICES = [
        ('pending', 'Pending'),           # Payment initiated, waiting for M-Pesa
        ('held', 'Held in Escrow'),       # Payment received, held until completion
        ('released', 'Released to Runner'), # Payment released to runner
        ('failed', 'Failed'),             # Payment failed
        ('refunded', 'Refunded'),         # Payment refunded to client
    ]
    
    PAYMENT_METHOD_CHOICES = [
        ('mpesa', 'M-Pesa'),
    ]
    
    errand = models.ForeignKey('Errand', on_delete=models.CASCADE, related_name='payments')
    client = models.ForeignKey('Client', on_delete=models.CASCADE, related_name='payments_made')
    runner = models.ForeignKey('Runner', on_delete=models.CASCADE, related_name='payments_received', null=True, blank=True)
    
    # Payment amounts
    total_amount = models.DecimalField(max_digits=10, decimal_places=2)  # What client pays
    runner_amount = models.DecimalField(max_digits=10, decimal_places=2)  # 80% to runner
    platform_commission = models.DecimalField(max_digits=10, decimal_places=2)  # 20% commission
    # Payment details
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES, default='mpesa')
    payment_status = models.CharField(max_length=20, choices=PAYMENT_STATUS_CHOICES, default='pending')
    
    # M-Pesa specific fields
    mpesa_phone_number = models.CharField(max_length=15)
    mpesa_receipt_number = models.CharField(max_length=50, blank=True, null=True)
    mpesa_checkout_request_id = models.CharField(max_length=100, blank=True, null=True)
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    released_at = models.DateTimeField(null=True, blank=True)
    
    class Meta:
        ordering = ['-created_at']
    
    def __str__(self):
        return f"Payment for {self.errand.title} - {self.payment_status}"
    def calculate_amounts(self):
        """Calculate runner amount and platform commission"""
        self.runner_amount = self.total_amount * Decimal('0.80')  # 80% to runner
        self.platform_commission = self.total_amount * Decimal('0.20')  # 20% commission
        self.save()
    
    def hold_in_escrow(self):
        """Mark payment as held in escrow after M-Pesa payment succeeds"""
        from django.utils import timezone
        self.payment_status = 'held'
        self.paid_at = timezone.now()
        self.save()
    
    def release_to_runner(self):
        """Release payment to runner after errand completion"""
        from django.utils import timezone
        self.payment_status = 'released'
        self.released_at = timezone.now()
        self.save()

    def calculate_amounts(self):
        """Calculate runner amount and platform commission"""
        self.runner_amount = self.total_amount * Decimal('0.80')  # 80% to runner
        self.platform_commission = self.total_amount * Decimal('0.20')  # 20% commission
        self.save()
    
    def hold_in_escrow(self):
        """Mark payment as held in escrow after M-Pesa payment succeeds"""
        from django.utils import timezone
        self.payment_status = 'held'
        self.paid_at = timezone.now()
        self.save()
    
    def release_to_runner(self):
        """Release payment to runner after errand completion"""
        from django.utils import timezone
        self.payment_status = 'released'
        self.released_at = timezone.now()
        self.save()


class ErrandMessage(models.Model):
    errand = models.ForeignKey(Errand, on_delete=models.CASCADE, related_name='messages')
    sender = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_errand_messages')
    message = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    def __str__(self):
        return f"Message on errand {self.errand_id} by {self.sender.username}"

#====================================================
# RATING (NEW)
# =====================================================
class Rating(models.Model):
    """
    Client rates a runner after errand completion
    """
    errand = models.OneToOneField(Errand, on_delete=models.CASCADE)
    runner = models.ForeignKey(Runner, on_delete=models.CASCADE, related_name='ratings')
    client = models.ForeignKey(Client, on_delete=models.CASCADE)
    
    # Rating from 1 to 5 stars
    rating = models.IntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text="Rating from 1 to 5 stars"
    )
    
    # Optional review text
    review = models.TextField(blank=True, null=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['errand', 'client']  # One rating per errand per client
    
    def __str__(self):
        return f"{self.rating} stars for {self.runner.profile.user.username} by {self.client.profile.user.username}"
    
    def save(self, *args, **kwargs):
        """
        Override save to update runner's average rating
        """
        super().save(*args, **kwargs)
        self.runner.update_rating()


class AdminAuditLog(models.Model):
    """Tracks privileged admin actions for accountability."""
    admin_user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='admin_audit_logs')
    action_type = models.CharField(max_length=80)
    target_type = models.CharField(max_length=80)
    target_id = models.PositiveIntegerField(null=True, blank=True)
    before_data = models.JSONField(null=True, blank=True)
    after_data = models.JSONField(null=True, blank=True)
    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.admin_user.username} {self.action_type} {self.target_type}#{self.target_id}"

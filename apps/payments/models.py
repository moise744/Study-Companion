from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()

class DonationTier(models.Model):
    TIER_TYPES = [
        ('one-time', 'One-Time'),
        ('monthly', 'Monthly'),
    ]
    
    name = models.CharField(max_length=100)
    tier_type = models.CharField(max_length=20, choices=TIER_TYPES, default='monthly')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    is_popular = models.BooleanField(default=False, help_text="Mark as popular tier")
    stripe_price_id = models.CharField(max_length=100, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.name} - ${self.amount}/{self.tier_type}"

class Donation(models.Model):
    DONATION_STATUS = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('refunded', 'Refunded'),
    ]
    
    DONATION_TYPES = [
        ('one-time', 'One-Time'),
        ('monthly', 'Monthly'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='donations')
    tier = models.ForeignKey(
        DonationTier, 
        on_delete=models.SET_NULL, 
        null=True, 
        blank=True,
        help_text="Only required for tiered donations"
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    donation_type = models.CharField(max_length=20, choices=DONATION_TYPES)
    status = models.CharField(max_length=20, choices=DONATION_STATUS, default='pending')
    currency = models.CharField(max_length=3, default='USD')
    stripe_payment_intent_id = models.CharField(max_length=200, blank=True, null=True)
    stripe_customer_id = models.CharField(max_length=200)
    stripe_subscription_id = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.user.username} - ${self.amount} ({self.donation_type})"
    
    @property
    def is_recurring(self):
        return self.donation_type == 'monthly'
    
    def is_active(self):
        if self.is_recurring:
            return self.status == 'completed'
        return True
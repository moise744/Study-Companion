from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone
from datetime import timedelta

class User(AbstractUser):
    email = models.EmailField(unique=True)
    is_premium = models.BooleanField(default=False)
    trial_start_date = models.DateTimeField(null=True, blank=True)
    subscription_end_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    stripe_customer_id = models.CharField(max_length=200, blank=True, null=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['username']
    
    def is_trial_active(self):
        if not self.trial_start_date:
            return False
        return timezone.now() < self.trial_start_date + timedelta(days=5)
    
    def trial_days_remaining(self):
        if not self.trial_start_date:
            return 0
        end_date = self.trial_start_date + timedelta(days=5)
        remaining = end_date - timezone.now()
        return max(0, remaining.days)
    
    def can_use_video_feature(self):
        return self.is_premium or self.is_trial_active()

class UserUsage(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='usage')
    words_processed = models.IntegerField(default=0)
    videos_processed = models.IntegerField(default=0)
    last_video_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
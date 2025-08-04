import logging  # 👈 Add this

from django.db.models.signals import post_save
from django.dispatch import receiver
from .models import User
import stripe

# Create a logger for this module
logger = logging.getLogger(__name__)  # 👈 Add this

@receiver(post_save, sender=User)
def create_stripe_customer(sender, instance, created, **kwargs):
    if created:
        try:
            customer = stripe.Customer.create(
                email=instance.email,
                name=instance.get_full_name() or instance.username,
            )
            instance.stripe_customer_id = customer.id
            instance.save()
        except Exception as e:
            logger.error(f"Error creating Stripe customer: {str(e)}")

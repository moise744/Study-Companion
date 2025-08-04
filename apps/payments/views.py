from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.views.generic import ListView, TemplateView
from django.conf import settings
from django.http import JsonResponse, HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from django.core.mail import send_mail
from django.contrib.auth import get_user_model
from django.urls import reverse
import stripe
import json
from datetime import timedelta
from django.utils import timezone
from .models import DonationTier, Donation
import logging

logger = logging.getLogger(__name__)
stripe.api_key = settings.STRIPE_SECRET_KEY
User = get_user_model()


# Support Us 

class SupportUsView(LoginRequiredMixin, TemplateView):
    template_name = 'payments/support_us.html'
    
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['tiers'] = DonationTier.objects.filter(is_active=True).order_by('amount')
        context['stripe_public_key'] = settings.STRIPE_PUBLISHABLE_KEY
        context['one_time_options'] = [5, 10, 25, 50, 100]
        return context


# Create Stripe Checkout Session

@login_required
def create_donation(request):
    if request.method != 'POST':
        return redirect('payments:support_us')
    
    amount = request.POST.get('amount')
    donation_type = request.POST.get('donation_type', 'one-time')
    tier_id = request.POST.get('tier_id')

    try:
        amount = float(amount)
        if amount <= 0:
            raise ValueError("Amount must be positive")
        if amount < 1:
            messages.error(request, "Minimum donation amount is $1")
            return redirect('payments:support_us')
    except (ValueError, TypeError):
        messages.error(request, "Please enter a valid donation amount")
        return redirect('payments:support_us')

    try:
       
        customer = None
        if hasattr(request.user, 'stripe_customer_id') and request.user.stripe_customer_id:
            try:
                customer = stripe.Customer.retrieve(request.user.stripe_customer_id)
            except stripe.error.StripeError:
                customer = None

        if not customer:
            customer = stripe.Customer.create(
                email=request.user.email,
                name=request.user.get_full_name() or request.user.username,
            )
            request.user.stripe_customer_id = customer.id
            request.user.save()

        # Generate dynamic URLs
        success_url = request.build_absolute_uri(reverse('payments:donation_success'))
        cancel_url = request.build_absolute_uri(reverse('payments:support_us'))

        # Create Stripe checkout session
        checkout_session = stripe.checkout.Session.create(
            customer=customer.id,
            payment_method_types=['card'],
            line_items=[{
                'price_data': {
                    'currency': 'usd',
                    'product_data': {
                        'name': f'Support AI Study Companion ({donation_type})',
                    },
                    'unit_amount': int(amount * 100),  # in cents
                },
                'quantity': 1,
            }],
            mode='payment',
            success_url=success_url,
            cancel_url=cancel_url,
            metadata={
                'user_id': request.user.id,
                'tier_id': tier_id,
                'donation_type': donation_type,
                'amount': str(amount)
            }
        )

        # Save donation record
        Donation.objects.create(
            user=request.user,
            amount=amount,
            donation_type=donation_type,
            stripe_payment_intent_id=checkout_session.payment_intent,
            stripe_customer_id=customer.id,
            status='pending',
            tier_id=tier_id if tier_id else None
        )

        return redirect(checkout_session.url)

    except Exception as e:
        logger.error(f'Error creating donation session: {str(e)}', exc_info=True)
        messages.error(request, 'Something went wrong. Please try again.')
        return redirect('payments:support_us')


@login_required
def donation_success(request):
    messages.success(request, 'Thank you for your generous donation!')
    
    try:
        send_mail(
            'Thank You for Your Donation - AI Study Companion',
            f'Hi {request.user.username},\n\nThank you for supporting AI Study Companion! '
            f'Your donation helps us keep this service free for everyone.\n\n'
            'We truly appreciate your generosity!\n\n'
            'Best regards,\nAI Study Companion Team',
            settings.DEFAULT_FROM_EMAIL,
            [request.user.email],
            fail_silently=True,
        )
    except Exception as e:
        logger.warning(f'Failed to send thank you email: {str(e)}')
    
    return render(request, 'payments/donation_success.html')


# Stripe Webhook Endpoint

@csrf_exempt
def stripe_webhook(request):
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')
    endpoint_secret = settings.STRIPE_WEBHOOK_SECRET

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, endpoint_secret
        )
    except ValueError as e:
        logger.error(f'Invalid payload: {str(e)}')
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError as e:
        logger.error(f'Invalid signature: {str(e)}')
        return HttpResponse(status=400)

    if event['type'] == 'checkout.session.completed':
        session = event['data']['object']
        try:
            payment_intent = session.get('payment_intent')
            if not payment_intent:
                logger.error('No payment_intent found in session')
                return HttpResponse(status=400)
                
            donation = Donation.objects.filter(
                stripe_payment_intent_id=payment_intent
            ).first()
            
            if donation:
                donation.status = 'completed'
                donation.save()
                
                try:
                    send_mail(
                        'Donation Received - AI Study Companion',
                        f'Thank you for your donation of ${donation.amount}!',
                        settings.DEFAULT_FROM_EMAIL,
                        [donation.user.email],
                        fail_silently=True,
                    )
                except Exception as e:
                    logger.error(f"Error sending thank you email: {str(e)}")
        except Exception as e:
            logger.error(f"Error handling successful donation: {str(e)}")

    return HttpResponse(status=200)


#  Donation History 

class DonationHistoryView(LoginRequiredMixin, ListView):
    model = Donation
    template_name = 'payments/donation_history.html'
    context_object_name = 'donations'
    paginate_by = 10

    def get_queryset(self):
        return Donation.objects.filter(user=self.request.user).order_by('-created_at')

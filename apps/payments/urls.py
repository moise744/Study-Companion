from django.urls import path
from . import views

app_name = 'payments'

urlpatterns = [
    

    path('support/', views.SupportUsView.as_view(), name='support_us'),
    path('donate/', views.create_donation, name='create_donation'),
    path('donation/success/', views.donation_success, name='donation_success'),
    path('donations/history/', views.DonationHistoryView.as_view(), name='donation_history'),

    path('webhook/', views.stripe_webhook, name='webhook'),
]
from django.shortcuts import render, redirect
from django.contrib.auth.views import LoginView, LogoutView
from django.views.generic import CreateView
from django.contrib import messages
from django.urls import reverse_lazy
from django.core.mail import send_mail
from django.conf import settings
from .models import User, UserUsage
from .forms import CustomUserCreationForm, EmailLoginForm

class CustomLoginView(LoginView):
    template_name = 'users/login.html'
    authentication_form = EmailLoginForm
    redirect_authenticated_user = True

class CustomLogoutView(LogoutView):
    next_page = '/'

class RegisterView(CreateView):
    model = User
    form_class = CustomUserCreationForm
    template_name = 'users/register.html'
    success_url = reverse_lazy('login')
    
    def form_valid(self, form):
        response = super().form_valid(form)
        user = form.save()

        # Create usage tracking
        UserUsage.objects.create(user=user)

        # Send welcome email
        try:
            send_mail(
                'Welcome to AI Study Companion!',
                f'Hi {user.username},\n\nWelcome to AI Study Companion! You can now start uploading content and generating study materials.\n\nBest regards,\nAI Study Companion Team',
                settings.DEFAULT_FROM_EMAIL,
                [user.email],
                fail_silently=True,
            )
        except:
            pass

        messages.success(self.request, 'Account created successfully! Please log in.')
        return response

from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.views.generic import TemplateView
from apps.uploads.models import Note
from apps.videos.models import VideoTranscript
from apps.summaries.models import Summary
from apps.flashcards.models import FlashcardSet
from apps.quizzes.models import Quiz

@login_required
def dashboard_index(request):
    user = request.user
    
    
    recent_notes = Note.objects.filter(user=user)[:5]
    recent_videos = VideoTranscript.objects.filter(user=user)[:5]
    recent_summaries = Summary.objects.filter(user=user)[:5]
    recent_flashcards = FlashcardSet.objects.filter(user=user)[:5]
    recent_quizzes = Quiz.objects.filter(user=user)[:5]
    
   
    usage = getattr(user, 'usage', None)
    if not usage:
        from apps.users.models import UserUsage
        usage = UserUsage.objects.create(user=user)
    
   
    total_notes = Note.objects.filter(user=user).count()
    total_videos = VideoTranscript.objects.filter(user=user).count()
    total_summaries = Summary.objects.filter(user=user).count()
    total_flashcards = FlashcardSet.objects.filter(user=user).count()
    total_quizzes = Quiz.objects.filter(user=user).count()
    
    context = {
        'user': user,
        'recent_notes': recent_notes,
        'recent_videos': recent_videos,
        'recent_summaries': recent_summaries,
        'recent_flashcards': recent_flashcards,
        'recent_quizzes': recent_quizzes,
        'usage': usage,
        'stats': {
            'total_notes': total_notes,
            'total_videos': total_videos,
            'total_summaries': total_summaries,
            'total_flashcards': total_flashcards,
            'total_quizzes': total_quizzes,
        },
        'trial_info': {
            'is_trial_active': user.is_trial_active(),
            'days_remaining': user.trial_days_remaining(),
            'can_use_video': user.can_use_video_feature(),
        }
    }
    
    return render(request, 'dashboard/index.html', context)

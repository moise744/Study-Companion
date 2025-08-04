from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.views.generic import ListView, DetailView, DeleteView
from django.urls import reverse_lazy
from django.contrib.contenttypes.models import ContentType
from .models import Summary
from .ai_service import AIService
from apps.uploads.models import Note
from apps.videos.models import VideoTranscript

@login_required
def generate_summary(request, content_type, object_id):
    # Get the content type
    if content_type == 'note':
        content_obj = get_object_or_404(Note, id=object_id, user=request.user)
        source_text = content_obj.content
        ct = ContentType.objects.get_for_model(Note)
    elif content_type == 'video':
        content_obj = get_object_or_404(VideoTranscript, id=object_id, user=request.user)
        source_text = content_obj.transcript_text
        ct = ContentType.objects.get_for_model(VideoTranscript)
    else:
        messages.error(request, 'Invalid content type')
        return redirect('dashboard:index')
    
    # Check if summary already exists
    existing_summary = Summary.objects.filter(
        user=request.user,
        content_type=ct,
        object_id=object_id
    ).first()
    
    if existing_summary:
        messages.info(request, 'Summary already exists for this content')
        return redirect('summaries:detail', pk=existing_summary.pk)
    
    # Generate summary
    ai_service = AIService()
    summary_text = ai_service.generate_summary(source_text)
    
    # Create summary object
    summary = Summary.objects.create(
        user=request.user,
        title=f"Summary: {content_obj.title}",
        content=summary_text,
        content_type=ct,
        object_id=object_id
    )
    
    messages.success(request, 'Summary generated successfully!')
    return redirect('summaries:detail', pk=summary.pk)

class SummaryListView(LoginRequiredMixin, ListView):
    model = Summary
    template_name = 'summaries/summary_list.html'
    context_object_name = 'summaries'
    paginate_by = 10
    
    def get_queryset(self):
        return Summary.objects.filter(user=self.request.user)

class SummaryDetailView(LoginRequiredMixin, DetailView):
    model = Summary
    template_name = 'summaries/summary_detail.html'
    context_object_name = 'summary'
    
    def get_queryset(self):
        return Summary.objects.filter(user=self.request.user)

class SummaryDeleteView(LoginRequiredMixin, DeleteView):
    model = Summary
    template_name = 'summaries/summary_confirm_delete.html'
    success_url = reverse_lazy('dashboard:index')
    
    def get_queryset(self):
        return Summary.objects.filter(user=self.request.user)
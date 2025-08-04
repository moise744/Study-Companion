from django.urls import path
from .views import (
    VideoTranscriptCreateView,
    VideoTranscriptListView,
    VideoTranscriptDetailView,
    VideoTranscriptDeleteView
)

app_name = 'videos'

urlpatterns = [
    path('create/', VideoTranscriptCreateView.as_view(), name='create_transcript'),
    path('list/', VideoTranscriptListView.as_view(), name='transcript_list'),
    path('<int:pk>/', VideoTranscriptDetailView.as_view(), name='transcript_detail'),
    path('<int:pk>/delete/', VideoTranscriptDeleteView.as_view(), name='transcript_delete'),
]
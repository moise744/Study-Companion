from django.urls import path
from .views import (
    generate_flashcards,
    FlashcardSetListView,
    FlashcardSetDetailView,
    study_flashcards,
    FlashcardSetDeleteView,
    update_difficulty
)

app_name = 'flashcards'  


urlpatterns = [
    path('generate/<str:content_type>/<int:object_id>/', generate_flashcards, name='generate'),
    path('', FlashcardSetListView.as_view(), name='list'),
    path('<int:pk>/', FlashcardSetDetailView.as_view(), name='detail'),
    path('<int:pk>/study/', study_flashcards, name='study'),
    path('<int:pk>/delete/', FlashcardSetDeleteView.as_view(), name='delete'),
    path('card/<int:pk>/update-difficulty/', update_difficulty, name='update_difficulty'),
]
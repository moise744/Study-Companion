

from django.urls import path
from . import views

app_name = 'quizzes'

urlpatterns = [
    path('generate/<str:content_type>/<int:object_id>/', views.generate_quiz, name='generate'),
    path('list/', views.QuizListView.as_view(), name='list'),
    path('<int:pk>/', views.QuizDetailView.as_view(), name='detail'),
    path('<int:pk>/take/', views.take_quiz, name='take'),
    path('result/<int:attempt_id>/', views.quiz_result, name='result'),
    path('<int:pk>/delete/', views.QuizDeleteView.as_view(), name='delete'),
]

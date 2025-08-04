from django.urls import path
from . import views

app_name = 'uploads'

urlpatterns = [
    path('create/', views.NoteCreateView.as_view(), name='create_note'),
    path('upload/', views.FileUploadView.as_view(), name='upload_file'),
    path('list/', views.NoteListView.as_view(), name='note_list'),
    path('<int:pk>/', views.NoteDetailView.as_view(), name='note_detail'),
    path('<int:pk>/delete/', views.NoteDeleteView.as_view(), name='note_delete'),
]

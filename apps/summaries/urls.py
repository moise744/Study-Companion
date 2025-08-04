

from django.urls import path
from . import views

app_name = 'summaries'

urlpatterns = [
    path('generate/<str:content_type>/<int:object_id>/', views.generate_summary, name='generate'),
    path('list/', views.SummaryListView.as_view(), name='list'),
    path('<int:pk>/', views.SummaryDetailView.as_view(), name='detail'),
    path('<int:pk>/delete/', views.SummaryDeleteView.as_view(), name='delete'),
]

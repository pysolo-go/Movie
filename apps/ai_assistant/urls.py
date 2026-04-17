from django.urls import path
from . import views

urlpatterns = [
    path('chat/', views.chat_page, name='chat_page'),
    path('api/chat/', views.chat_api, name='chat_api'),
    path('api/sessions/', views.get_sessions, name='get_sessions'),
    path('api/sessions/<str:session_id>/', views.get_session_messages, name='get_session_messages'),
    path('api/sessions/<str:session_id>/delete/', views.delete_session, name='delete_session'),
]

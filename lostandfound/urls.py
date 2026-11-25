from django.urls import path
from . import views

urlpatterns = [
    path('', views.register, name='register'),
    path('verify-email/<str:token>/',views.verify_email,name='verify_email'),
    path('resend-verification/',views.resend_verification,name='resend_verification'),
    path('home', views.home, name='home'),
    path('search', views.search_items, name='search_items'),
    path('login/', views.login, name='login'),
    path('report-lost/', views.report_lost_item, name='report_lost_item'),
    path('report-found/', views.report_found_item, name='report_found_item'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('logout/', views.logout, name='logout'),
    path('claim/<int:item_id>/', views.claim_item, name='claim_item'),
    path('edit-item/<int:item_id>/', views.edit_item, name='edit_item'),
    path('delete-item/<int:item_id>/', views.delete_item, name='delete_item'),
    path('admin-verification/', views.admin_verification, name='admin_verification'),
    path('admin-claims/', views.admin_claims, name='admin_claims'),
    path('mark-item-resolved/<int:item_id>/',views.mark_item_resolved,name='mark_item_resolved'),
]
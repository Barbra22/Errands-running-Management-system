from django.urls import path
from . import views

urlpatterns = [
    # Authentication endpoints
    path('api/auth/register/client/', views.register_client, name='register-client'),
    path('api/auth/register/runner/', views.register_runner, name='register-runner'),
    path('api/auth/login/', views.user_login, name='login'),
    path('api/auth/logout/', views.user_logout, name='logout'),
    path('api/auth/user/', views.current_user, name='current-user'),

 # Errand endpoints

    path('api/errands/create/', views.create_errand, name='create-errand'),
    path('api/errands/my-errands/', views.my_errands, name='my-errands'),
    path('api/errands/available/', views.available_errands, name='available-errands'),
    path('api/errands/accept/<int:errand_id>/', views.accept_errand, name='accept-errand'),
    path('api/errands/complete/<int:errand_id>/', views.complete_errand, name='complete-errand'),
    path('api/errands/messages/<int:errand_id>/', views.errand_messages, name='errand-messages'),
    path('api/errands/<int:errand_id>/', views.errand_detail, name='errand-detail'),
    path('api/errands/', views.all_errands, name='all-errands'),
    
    # Payment endpoints
    path('api/payments/create/', views.create_payment, name='create-payment'),
    path('api/payments/my-payments/', views.my_payments, name='my-payments'),
    path('api/payments/my-earnings/', views.my_earnings, name='my-earnings'),
    path('api/payments/all/', views.all_payments, name='all-payments'),
    path('api/payments/<int:payment_id>/', views.payment_detail, name='payment-detail'),
    path('api/payments/update/<int:payment_id>/', views.update_payment_status, name='update-payment-status'),
    # Use a slightly different prefix for the STK push endpoint to avoid any
    # over‑aggressive browser/extension filters on "/payments/initiate/".
    path('api/mpesa/initiate/<int:errand_id>/', views.initiate_payment, name='initiate_payment'),
    path('api/payments/callback/', views.mpesa_callback, name='mpesa_callback'),
    path('api/payments/release/<int:payment_id>/', views.release_payment, name='release_payment'),
    path('api/payments/withdraw/', views.withdraw_earnings, name='withdraw_earnings'),
    path('api/payments/status/<int:payment_id>/', views.check_payment_status, name='check_payment_status'),
    path('api/payments/b2c/result/', views.mpesa_b2c_result, name='mpesa_b2c_result'),
    path('api/payments/b2c/timeout/', views.mpesa_b2c_timeout, name='mpesa_b2c_timeout'),
    
    # Rating endpoints
    path('api/ratings/create/', views.create_rating, name='create-rating'),
    path('api/ratings/runner/<int:runner_id>/', views.runner_ratings, name='runner-ratings'),
    path('api/ratings/my-ratings-given/', views.my_ratings_given, name='my-ratings-given'),
    path('api/ratings/my-ratings-received/', views.my_ratings_received, name='my-ratings-received'),
    path('api/ratings/top-runners/', views.top_runners, name='top-runners'),
    path('api/ratings/<int:rating_id>/', views.rating_detail, name='rating-detail'),

    # Admin endpoints
    path('api/admin/overview/', views.admin_overview, name='admin-overview'),
    path('api/admin/users/', views.admin_users, name='admin-users'),
    path('api/admin/users/<int:user_id>/status/', views.admin_update_user_status, name='admin-user-status'),
    path('api/admin/errands/', views.admin_errands, name='admin-errands'),
    path('api/admin/errands/<int:errand_id>/status/', views.admin_update_errand_status, name='admin-errand-status'),
    path('api/admin/payments/', views.admin_payments, name='admin-payments'),
    path('api/admin/payments/export/', views.admin_export_payments_csv, name='admin-payments-export'),
    path('api/admin/withdrawals/', views.admin_withdrawals, name='admin-withdrawals'),
    path('api/admin/withdrawals/export/', views.admin_export_withdrawals_csv, name='admin-withdrawals-export'),
    path('api/admin/audit-logs/', views.admin_audit_logs, name='admin-audit-logs'),
]



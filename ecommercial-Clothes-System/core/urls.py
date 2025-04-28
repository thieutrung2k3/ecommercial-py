from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import UserRegistrationView, OTPVerificationView, ResendOTPView, LoginView, UserProfileView, \
    UserProfileUpdateView, ChangePasswordView, DeleteAccountView, ForgotPasswordRequestView, ResetPasswordView

app_name = 'core'

urlpatterns = [
    # Public APIs
    path('register/', UserRegistrationView.as_view(), name='user-registration'),
    path('verify-otp/', OTPVerificationView.as_view(), name='otp-verification'),
    path('resend-otp/', ResendOTPView.as_view(), name='resend-otp'),

    path('login/', LoginView.as_view(), name='login'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
    path('forgot-password/', ForgotPasswordRequestView.as_view(), name='forgot-password'),
    path('reset-password/', ResetPasswordView.as_view(), name='reset-password'),

    # Protected APIs - Require Bearer token
    path('profile/', UserProfileView.as_view(), name='user-profile'),
    path('profile/update/', UserProfileUpdateView.as_view(), name='user-profile-update'),
    path('profile/change-password/', ChangePasswordView.as_view(), name='user-change-password'),
    path('profile/delete-account/', DeleteAccountView.as_view(), name='user-delete-account'),

]

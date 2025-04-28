from rest_framework import status, permissions
from rest_framework.views import APIView
from django.contrib.auth import get_user_model

from .models import OTP
from .serializers import UserRegistrationSerializer, OTPVerificationSerializer, LoginSerializer, \
    DeleteAccountSerializer, ChangePasswordSerializer, UserUpdateSerializer, ResetPasswordSerializer, \
    ForgotPasswordRequestSerializer
from .otp_manager import OTPManager
from core.responses.utils import send_otp_email, send_password_reset_email
from core.responses.response import APIResponse
from rest_framework_simplejwt.tokens import RefreshToken

User = get_user_model()

# Public APIs - No authentication required
class UserRegistrationView(APIView):
    permission_classes = [permissions.AllowAny]  # Public API
    
    def post(self, request):
        serializer = UserRegistrationSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.save()
            
            # Generate OTP and send email using OTPManager
            otp_code = OTPManager.generate_otp(user.email)
            send_otp_email(user, otp_code)
            
            return APIResponse.success(
                data={"email": user.email, "role": user.role},
                message="Đăng ký thành công. Vui lòng kiểm tra email để lấy mã xác minh.",
                status_code=status.HTTP_201_CREATED
            )
        return APIResponse.error(
            message="Registration failed",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )

class OTPVerificationView(APIView):
    permission_classes = [permissions.AllowAny]  # Public API
    
    def post(self, request):
        serializer = OTPVerificationSerializer(data=request.data)
        if serializer.is_valid():
            email = serializer.validated_data['email']
            otp_code = serializer.validated_data['otp_code']
            
            # Validate OTP using OTPManager
            if OTPManager.validate_otp(email, otp_code):
                user = User.objects.get(email=email)
                
                # Activate user account
                user.status = 'active'
                user.save()
                
                return APIResponse.success(
                    data={"status": user.status},
                    message="Xác minh tài khoản thành công. Bây giờ bạn có thể đăng nhập.",
                    status_code=status.HTTP_200_OK
                )
            
            return APIResponse.error(
                message="Mã OTP không hợp lệ hoặc đã hết hạn.",
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        return APIResponse.error(
            message="Xác minh không thành công.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )

class ResendOTPView(APIView):
    permission_classes = [permissions.AllowAny]  # Public API
    
    def post(self, request):
        email = request.data.get('email')
        if not email:
            return APIResponse.error(
                errors={"email": "Trường này là bắt buộc."},
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist:
            return APIResponse.error(
                errors={"email": "Người dùng có email này không tồn tại."},
                status_code=status.HTTP_404_NOT_FOUND
            )
        
        if user.status == 'active':
            return APIResponse.error(
                message="Người dùng đã được xác minh.",
                status_code=status.HTTP_400_BAD_REQUEST
            )
        
        # Generate a new OTP and send email
        otp_code = OTPManager.generate_otp(user.email)
        send_otp_email(user, otp_code)
        
        return APIResponse.success(
            data={"email": user.email},
            message="Mã xác minh đã được gửi tới email của bạn.",
            status_code=status.HTTP_200_OK
        )

class LoginView(APIView):
    permission_classes = [permissions.AllowAny]  # Public API
    
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        if serializer.is_valid():
            user = serializer.validated_data['user']
            
            # Generate tokens
            refresh = RefreshToken.for_user(user)
            
            # Add custom claims to the token
            refresh['user_id'] = str(user.id)
            refresh['role'] = user.role
            
            return APIResponse.success(
                data={
                    "refresh": str(refresh),
                    "access": str(refresh.access_token),
                    "user": {
                        "id": user.id,
                        "email": user.email,
                        "full_name": user.full_name,
                        "role": user.role
                    }
                },
                message="Đăng nhập thành công",
                status_code=status.HTTP_200_OK
            )
        
        return APIResponse.error(
            message="Đăng nhập không thành công.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )

# Protected API example - Requires authentication (Bearer token)
class UserProfileView(APIView):
    # No need to specify permission_classes here since IsAuthenticated is the default
    def get(self, request):
        user = request.user
        return APIResponse.success(
            data={
                "id": user.id,
                "email": user.email,
                "full_name": user.full_name,
                "phone": user.phone,
                "role": user.role,
                "status": user.status
            },
            message="Hồ sơ đã được lấy lại thành công",
            status_code=status.HTTP_200_OK
        )


class UserProfileUpdateView(APIView):
    """View for updating user profile information"""
    permission_classes = [permissions.IsAuthenticated]

    def put(self, request):
        serializer = UserUpdateSerializer(request.user, data=request.data, partial=True)
        if serializer.is_valid():
            serializer.save()
            return APIResponse.success(
                data=serializer.data,
                message="Profile updated successfully.",
                status_code=status.HTTP_200_OK
            )
        return APIResponse.error(
            message="Profile update failed.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )


class ChangePasswordView(APIView):
    """View for changing user password"""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        if serializer.is_valid():
            user = request.user

            # Check if current password is correct
            if not user.check_password(serializer.validated_data['current_password']):
                return APIResponse.error(
                    message="Password change failed.",
                    errors={"current_password": "Current password is incorrect."},
                    status_code=status.HTTP_400_BAD_REQUEST
                )

            # Set new password
            user.set_password(serializer.validated_data['new_password'])
            user.save()

            return APIResponse.success(
                message="Password changed successfully. Please login again with your new password.",
                status_code=status.HTTP_200_OK
            )

        return APIResponse.error(
            message="Password change failed.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )


class DeleteAccountView(APIView):
    """View for deleting user account"""
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = DeleteAccountSerializer(data=request.data)
        if serializer.is_valid():
            user = request.user

            # Verify password before deleting account
            if not user.check_password(serializer.validated_data['password']):
                return APIResponse.error(
                    message="Account deletion failed.",
                    errors={"password": "Password is incorrect."},
                    status_code=status.HTTP_400_BAD_REQUEST
                )

            # Proceed with account deletion
            user_email = user.email
            user.delete()

            return APIResponse.success(
                data={"email": user_email},
                message="Your account has been permanently deleted.",
                status_code=status.HTTP_200_OK
            )

        return APIResponse.error(
            message="Account deletion failed.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )


class ForgotPasswordRequestView(APIView):
    """View for initiating password reset process"""
    permission_classes = [permissions.AllowAny]  # Public API

    def post(self, request):
        serializer = ForgotPasswordRequestSerializer(data=request.data)
        if serializer.is_valid():
            email = serializer.validated_data['email']

            try:
                user = User.objects.get(email=email)

                # Generate OTP for password reset
                otp_code = OTPManager.generate_otp(email)

                # Send password reset email
                send_password_reset_email(user, otp_code)

                return APIResponse.success(
                    data={"email": email},
                    message="Password reset instructions have been sent to your email.",
                    status_code=status.HTTP_200_OK
                )
            except User.DoesNotExist:
                # For security reasons, we still return a success response
                # even if the email doesn't exist in our database
                return APIResponse.success(
                    message="If your email exists in our system, password reset instructions have been sent.",
                    status_code=status.HTTP_200_OK
                )

        return APIResponse.error(
            message="Failed to process password reset request.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )


class ResetPasswordView(APIView):
    """View for resetting password using OTP"""
    permission_classes = [permissions.AllowAny]  # Public API

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        if serializer.is_valid():
            email = serializer.validated_data['email']
            otp_code = serializer.validated_data['otp_code']
            new_password = serializer.validated_data['new_password']

            # Validate OTP using OTPManager
            if OTPManager.validate_otp(email, otp_code):
                user = User.objects.get(email=email)

                # Set new password
                user.set_password(new_password)
                user.save()

                # Delete the OTP after successful password reset
                try:
                    otp = OTP.objects.get(user=user, code=otp_code)
                    otp.delete()
                except OTP.DoesNotExist:
                    pass

                return APIResponse.success(
                    message="Your password has been reset successfully. You can now log in with your new password.",
                    status_code=status.HTTP_200_OK
                )

            return APIResponse.error(
                message="Invalid or expired OTP code.",
                status_code=status.HTTP_400_BAD_REQUEST
            )

        return APIResponse.error(
            message="Password reset failed.",
            errors=serializer.errors,
            status_code=status.HTTP_400_BAD_REQUEST
        )

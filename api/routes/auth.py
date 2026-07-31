"""Auth API routes."""
from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException, status
from Application.DTOs.UpdateUserDTO import UpdateUserDTO
from api.schemas.authSchema import (
    ForgotPasswordRequest,
    VerifyOTPRequest,
    VerifyOTPResponse,
    ResetPasswordRequest,
    LoginRequest,
    ProfileResponse,
    RegisterRequest,
    SocialTokenRequest,
    UpdateProfileRequest,
    UserResponse,
)
from Core.email_sender import send_reset_email
from Core.dependencies import get_authentication_service, get_current_user
from Application.Services.AuthenticationService import (
    AuthenticationService,
    EmailAlreadyRegisteredError,
)
from Application.DTOs.AuthResultDTO import AuthResult

router = APIRouter(prefix="/auth", tags=["auth"])

# --- Dependency Aliases ---
AuthServiceDep = Annotated[AuthenticationService, Depends(get_authentication_service)]
CurrentUser = Annotated[AuthResult, Depends(get_current_user)]


@router.post("/register", response_model=UserResponse)
async def register(
    body: RegisterRequest,
    auth_service: AuthServiceDep,
) -> UserResponse:
    """Register a new user. Returns user info and JWT."""
    try:
        result = await auth_service.register(
            full_name=body.full_name, email=body.email, 
            password=body.password, phone_number=body.phone_number, 
            country=body.country,
            gender=body.gender,
        )
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    return UserResponse(full_name=result.full_name, email=result.email, token=result.token)


@router.post("/login", response_model=UserResponse)
async def login(
    body: LoginRequest,
    auth_service: AuthServiceDep,
) -> UserResponse:
    """Login with email/password. Returns user info and JWT."""
    result = await auth_service.login(email=body.email, password=body.password)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    return UserResponse(full_name=result.full_name, email=result.email, token=result.token)


@router.post("/firebase", response_model=UserResponse)
async def firebase_sign_in(
    body: SocialTokenRequest,
    auth_service: AuthServiceDep,
) -> UserResponse:
    """Sign in / register via a Firebase ID token (Google or Apple).

    Flutter obtains the token with `FirebaseAuth.instance.currentUser?.getIdToken()`
    after signing in with GoogleAuthProvider or AppleAuthProvider.
    """
    result = await auth_service.firebase_sign_in(body.token)
    if not result:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Firebase token",
        )
    return UserResponse(full_name=result.full_name, email=result.email, token=result.token)


@router.post("/forgot-password", status_code=status.HTTP_200_OK)
async def forgot_password(
    body: ForgotPasswordRequest,
    auth_service: AuthServiceDep,
) -> dict:
    """Send a password reset OTP to the given email (if it exists)."""
    otp = await auth_service.forgot_password(body.email)
    if otp:
        try:
            send_reset_email(to_email=body.email, otp=otp)
        except Exception:
            # Log but don't expose SMTP errors to the client
            pass
    # Always return 200 — don't reveal whether the email exists
    return {"message": "If this email is registered, an OTP has been sent."}


@router.post("/verify-otp", response_model=VerifyOTPResponse)
async def verify_otp(
    body: VerifyOTPRequest,
    auth_service: AuthServiceDep,
) -> VerifyOTPResponse:
    """Verify the 6-digit OTP and return a reset token."""
    reset_token = await auth_service.verify_otp(email=body.email, otp=body.otp)
    if not reset_token:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired OTP",
        )
    return VerifyOTPResponse(reset_token=reset_token)


@router.post("/reset-password", status_code=status.HTTP_200_OK)
async def reset_password(
    body: ResetPasswordRequest,
    auth_service: AuthServiceDep,
) -> dict:
    """Reset password using the reset token."""
    success = await auth_service.reset_password(reset_token=body.reset_token, new_password=body.new_password)
    if not success:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired reset token",
        )
    return {"message": "Password successfully reset."}


@router.get("/me", response_model=ProfileResponse)
async def me(
    current_user: CurrentUser,
    auth_service: AuthServiceDep,
) -> ProfileResponse:
    """Return current authenticated user (from JWT)."""
    user = await auth_service.get_user_by_id(current_user.id)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return ProfileResponse(
        full_name=user.full_name,
        email=user.email,
        phone_number=user.phone_number,
        country=user.country,
        gender=user.gender,
    )
    


@router.patch("/me", response_model=ProfileResponse)
async def update_profile(
    body: UpdateProfileRequest,
    current_user: CurrentUser,
    auth_service: AuthServiceDep,
) -> ProfileResponse:
    """Update current user profile (full_name, email, and/or password). Returns updated user and new token."""
    try:
        request = UpdateUserDTO(
            id=current_user.id,
            full_name=body.full_name,
            email=body.email,
            password=body.password,
            phone_number=body.phone_number,
            country=body.country,
            gender=body.gender,
        )
        result = await auth_service.update_profile(request)
    except EmailAlreadyRegisteredError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )
    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )
    return ProfileResponse(
        full_name=result.full_name,
        email=result.email,
        phone_number=result.phone_number,
        country=result.country,
        gender=result.gender,
    )
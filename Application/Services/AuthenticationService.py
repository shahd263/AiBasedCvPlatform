"""Authentication service: register, login, social auth, forgot password (async)."""
from Application.DTOs.AuthResultDTO import AuthResult
from Application.DTOs.UpdateUserDTO import UpdateUserDTO
from Application.DTOs.profileDTO import ProfileDTO
from Core.firebase_verifier import verify_firebase_token
from Core.security import create_access_token, create_reset_token, decode_token, hash_password, verify_password
from Infrastructure.Repositories.user_repository import UserRepository


class EmailAlreadyRegisteredError(Exception):
    """Raised when registering with an email that already exists."""

    pass


class AuthenticationService:
    """Handles user registration, login, current user, and logout."""

    def __init__(self, user_repository: UserRepository) -> None:
        self._user_repository = user_repository

    async def register(self, full_name: str, email: str, password: str, phone_number: str, country: str, gender: str) -> AuthResult:
        """Register a new user: hash password, save, return JWT."""
        if await self._email_exists(email):
            raise EmailAlreadyRegisteredError(f"Email already registered: {email}")
        user = await self._user_repository.create_user(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            phone_number=phone_number,
            country=country,    
            gender=gender,
        )
        token = create_access_token(user_id=user.id, email=user.email)
        return AuthResult(id=user.id, full_name=user.full_name, email=user.email, token=token)

    async def login(self, email: str, password: str) -> AuthResult | None:
        """Validate email/password and return JWT or None."""
        user = await self._user_repository.get_by_email(email)
        if not user or not verify_password(password, user.password):
            return None
        token = create_access_token(user_id=user.id, email=user.email)
        return AuthResult(id=user.id, full_name=user.full_name, email=user.email, token=token)

    async def get_current_user(self, token: str) -> AuthResult | None:
        """Decode JWT and return user info or None."""
        payload = decode_token(token)
        if not payload:
            return None
        user_id_str = payload.get("sub")
        email = payload.get("email")
        if not user_id_str or not email:
            return None
        try:
            user_id = int(user_id_str)
        except ValueError:
            return None
        user = await self._user_repository.get_by_id(user_id)
        if not user:
            return None
        return AuthResult(id=user.id, full_name=user.full_name, email=user.email, token=token)

    async def get_user_by_id(self, user_id: int) -> ProfileDTO | None:
        user = await self._user_repository.get_by_id(user_id)
        if not user:
            return None
        return ProfileDTO(
            full_name=user.full_name,
            email=user.email,
            phone_number=user.phone_number,
            country=user.country,
            gender=user.gender,
        )

    async def update_profile(self, request: UpdateUserDTO) -> ProfileDTO | None:
        """Update current user profile. Returns new AuthResult or None."""
        email_normalized = request.email.strip().lower()
        existing = await self._user_repository.get_by_email(email_normalized)
        if existing and existing.id != request.id:
            raise EmailAlreadyRegisteredError(f"Email already registered: {request.email}")
        if request.password is not None and request.password:
            request.password = hash_password(request.password)
        else:
            request.password = None
        if request.phone_number is not None and request.phone_number.strip():
            request.phone_number = request.phone_number.strip()
        if request.country is not None and request.country.strip():
            request.country = request.country.strip()
        if request.gender is not None and request.gender.strip():
            request.gender = request.gender.strip()
        user = await self._user_repository.update_user(request)
        if not user:
            return None
        return ProfileDTO(
            full_name=user.full_name,
            email=user.email,
            phone_number=user.phone_number,
            country=user.country,
            gender=user.gender,
        )

    async def firebase_sign_in(self, firebase_token: str) -> AuthResult | None:
        """Verify a Firebase ID token (from Google or Apple sign-in).

        Returns the existing or newly created user with an app JWT.
        """
        payload = verify_firebase_token(firebase_token)
        if not payload:
            return None
        email: str = payload.get("email", "")
        full_name: str = payload.get("name", "") or email.split("@")[0]
        if not email:
            return None
        return await self._social_find_or_create(email=email, full_name=full_name)

    async def _social_find_or_create(self, email: str, full_name: str) -> AuthResult:
        """Return existing user by email, or create a new social user."""
        user = await self._user_repository.get_by_email(email)
        if not user:
            user = await self._user_repository.create_user(
                full_name=full_name,
                email=email,
                password_hash="",   # no password for social users
                phone_number="",
                country="",
                gender="",
            )
        token = create_access_token(user_id=user.id, email=user.email)
        return AuthResult(id=user.id, full_name=user.full_name, email=user.email, token=token)

    async def forgot_password(self, email: str) -> str | None:
        """Generate a 6-digit OTP if the email exists. Returns the OTP or None."""
        user = await self._user_repository.get_by_email(email)
        if not user:
            return None
        import random
        from datetime import datetime, timedelta
        
        otp = f"{random.randint(0, 999999):06d}"
        expire = datetime.utcnow() + timedelta(minutes=10)
        await self._user_repository.set_reset_otp(user.id, otp, expire)
        return otp

    async def verify_otp(self, email: str, otp: str) -> str | None:
        """Verify the 6-digit OTP. Returns a reset_token if valid."""
        otp_data = await self._user_repository.get_reset_otp(email)
        if not otp_data or otp_data["otp"] != otp:
            return None
        from datetime import datetime
        if otp_data["expire"] and datetime.utcnow() > otp_data["expire"]:
            return None
        
        # Valid OTP, clear it
        await self._user_repository.set_reset_otp(otp_data["user_id"], None, None)
        
        # Need email for create_reset_token, we can query it
        user = await self._user_repository.get_by_id(otp_data["user_id"])
        if not user:
             return None
        return create_reset_token(user_id=user.id, email=user.email)

    async def reset_password(self, reset_token: str, new_password: str) -> bool:
        """Reset the user's password using the provided token."""
        payload = decode_token(reset_token)
        if not payload or payload.get("purpose") != "reset":
            return False
        user_id_str = payload.get("sub")
        if not user_id_str:
            return False
        
        user = await self._user_repository.get_by_id(int(user_id_str))
        if not user:
            return False
            
        hashed = hash_password(new_password)
        await self._user_repository.update_password(user.id, hashed)
        return True

    async def _email_exists(self, email: str) -> bool:
        email_normalized = email.strip().lower()
        existing = await self._user_repository.get_by_email(email_normalized)
        return existing is not None

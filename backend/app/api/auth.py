from datetime import datetime, timedelta, timezone
import smtplib
from email.message import EmailMessage
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.api.deps import get_current_user, get_token_payload
from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    verify_password,
)
from app.database.session import get_db
from app.models.db_models import AuditLog, PasswordResetToken, RevokedToken, User
from app.schemas.auth import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    ResetPasswordRequest,
    TokenResponse,
    UserLoginRequest,
    UserOut,
    UserRegisterRequest,
    UserUpdateRequest,
)

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _log_audit(db: Session, user_id: int | None, action: str, details: str | None = None) -> None:
    db.add(AuditLog(user_id=user_id, action=action, details=details))


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    user = User(
        full_name=payload.full_name,
        email=normalized_email,
        password_hash=hash_password(payload.password),
        institution=payload.institution.strip() if payload.institution else None,
        role="researcher",
        is_active=True,
    )
    db.add(user)
    db.flush()
    _log_audit(db, user.id, "user_registered", f"Registered researcher account {normalized_email}")
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(payload: UserLoginRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        _log_audit(db, user.id if user else None, "login_failed", f"Failed login for {normalized_email}")
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email address or password.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account is deactivated.",
        )

    expire_minutes = (
        settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 60
        if payload.remember_me
        else settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    token, _, _ = create_access_token(
        subject=str(user.id),
        expires_delta=timedelta(minutes=expire_minutes),
        extra_claims={"email": user.email, "role": user.role},
    )
    _log_audit(db, user.id, "user_logged_in", f"remember_me={payload.remember_me}")
    db.commit()
    return TokenResponse(
        access_token=token,
        token_type="bearer",
        expires_in=expire_minutes * 60,
        user=UserOut.model_validate(user),
    )


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.put("/me", response_model=UserOut)
def update_me(
    payload: UserUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        current_user.full_name = payload.full_name.strip()
    if payload.institution is not None:
        current_user.institution = payload.institution.strip() or None
    _log_audit(db, current_user.id, "profile_updated", "Updated user profile metadata")
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    current_user.password_hash = hash_password(payload.new_password)
    _log_audit(db, current_user.id, "password_changed", "Password updated by authenticated user")
    db.commit()
    return {"message": "Password updated successfully."}


@router.post("/logout")
def logout(
    token_payload: dict = Depends(get_token_payload),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    jti = token_payload.get("jti")
    exp_ts = token_payload.get("exp")
    expires_at = (
        datetime.fromtimestamp(exp_ts, tz=timezone.utc)
        if exp_ts
        else datetime.now(timezone.utc) + timedelta(hours=2)
    )
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
    _log_audit(db, current_user.id, "user_logged_out", "JWT token revoked")
    db.commit()
    return {"message": "Logged out successfully."}


@router.post("/forgot-password", response_model=ForgotPasswordResponse)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.smtp_configured:
        return ForgotPasswordResponse(
            email_sent=False,
            smtp_configured=False,
            message=(
                "Email delivery is not configured on this server (SMTP_HOST/SMTP_FROM not set). "
                "No password reset email was sent. Configure SMTP settings in backend/.env or contact your system administrator."
            ),
        )

    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if user:
        raw_token, token_hash = generate_reset_token()
        reset_entry = PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        db.add(reset_entry)
        _log_audit(db, user.id, "password_reset_requested", f"SMTP reset initiated for {normalized_email}")
        db.commit()

        msg = EmailMessage()
        msg["Subject"] = "PathDSP Password Reset"
        msg["From"] = settings.SMTP_FROM
        msg["To"] = user.email
        msg.set_content(
            f"A password reset was requested for your PathDSP account.\n\n"
            f"Reset token (valid for 15 minutes): {raw_token}\n\n"
            f"If you did not request this, please ignore this email."
        )
        try:
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as server:
                server.starttls()
                if settings.SMTP_USER and settings.SMTP_PASSWORD:
                    server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                server.send_message(msg)
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"SMTP delivery failed: {exc}",
            )

    return ForgotPasswordResponse(
        email_sent=True,
        smtp_configured=True,
        message="If an account matches that email address, password reset instructions have been sent.",
    )


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    token_hash = hash_reset_token(payload.token)
    entry = (
        db.query(PasswordResetToken)
        .filter(PasswordResetToken.token_hash == token_hash)
        .first()
    )
    now = datetime.now(timezone.utc)
    if not entry or entry.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token.")
    expires_at = entry.expires_at if entry.expires_at.tzinfo else entry.expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired.")

    user = db.query(User).filter(User.id == entry.user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    user.password_hash = hash_password(payload.new_password)
    entry.used_at = now
    _log_audit(db, user.id, "password_reset_completed", "Password reset via token")
    db.commit()
    return {"message": "Password has been reset successfully."}

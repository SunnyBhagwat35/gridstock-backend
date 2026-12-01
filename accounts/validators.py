from django.core.exceptions import ValidationError


class PasswordShapeValidator:
    """12–128 characters (the minimum is also enforced by MinimumLengthValidator) and no whitespace."""

    max_length = 128

    def validate(self, password, user=None):
        if len(password) > self.max_length:
            raise ValidationError(f"Use at most {self.max_length} characters.", code="password_too_long")
        if any(ch.isspace() for ch in password):
            raise ValidationError("Passwords cannot contain spaces.", code="password_whitespace")

    def get_help_text(self):
        return "Your password must be at most 128 characters and contain no spaces."

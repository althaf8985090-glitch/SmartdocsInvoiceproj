"""Failures the API can explain without revealing secrets or SQL."""

from __future__ import annotations


class AppError(Exception):
    """A request failed for a reason the client can be told.

    Attributes:
        status_code: HTTP status for the response.
        code: Stable machine-readable code.
        message: Sentence safe to show. It never includes a password or a path.
    """

    status_code = 400
    code = "request_rejected"

    def __init__(self, message: str) -> None:
        """Store the client message.

        Args:
            message: Sentence safe to show.
        """
        super().__init__(message)
        self.message = message


class LoginRejected(AppError):
    """Sign-in failed. The message is the same for every cause."""

    status_code = 401
    code = "login_rejected"

    def __init__(self) -> None:
        """Use the single public sign-in failure sentence."""
        super().__init__("The email or password was not accepted.")


class AuthenticationRequired(AppError):
    """The request has no usable session."""

    status_code = 401
    code = "authentication_required"

    def __init__(self) -> None:
        """Use the public signed-out sentence."""
        super().__init__("Sign in is required.")


class CsrfRejected(AppError):
    """The CSRF header does not match the cookie."""

    status_code = 403
    code = "csrf_rejected"

    def __init__(self) -> None:
        """Use the public verification sentence."""
        super().__init__("The request could not be verified.")


class PermissionDenied(AppError):
    """The signed-in role cannot perform the action."""

    status_code = 403
    code = "permission_denied"

    def __init__(self) -> None:
        """Use the public authorisation sentence."""
        super().__init__("You cannot perform that action.")


class PasswordChangeRequired(AppError):
    """A temporary password must be replaced before other work."""

    status_code = 403
    code = "password_change_required"

    def __init__(self) -> None:
        """Tell the signed-in person to replace the temporary password."""
        super().__init__("Change the temporary password before continuing.")


class LastAdminProtected(AppError):
    """The change would leave the council with no active administrator."""

    status_code = 403
    code = "last_admin"

    def __init__(self) -> None:
        """Use the last-administrator sentence."""
        super().__init__("The last active administrator cannot be removed.")


class EmailAlreadyUsed(AppError):
    """An admin tried to create an email that is already stored."""

    status_code = 409
    code = "email_in_use"

    def __init__(self) -> None:
        """Tell the admin the email is taken. Sign-in does not use this."""
        super().__init__("An account with that email already exists.")


class InvalidEmail(AppError):
    """An administrator supplied an email address that cannot be stored."""

    status_code = 422
    code = "invalid_email"

    def __init__(self) -> None:
        """Use the email sentence without repeating the address."""
        super().__init__("That email address cannot be used.")


class InvalidPassword(AppError):
    """A new password failed the policy. The password is not repeated."""

    status_code = 422
    code = "invalid_password"

    def __init__(self, message: str) -> None:
        """Use the sentence that names each missing rule.

        Args:
            message: Public explanation. It must not include the password.
        """
        super().__init__(message)


class PasswordMismatch(AppError):
    """The two new passwords were not the same. Neither value is repeated."""

    status_code = 422
    code = "password_mismatch"

    def __init__(self) -> None:
        """Tell the person to type the same password twice."""
        super().__init__("The passwords do not match.")


class ProfileRejected(AppError):
    """A first-login detail cannot be stored."""

    status_code = 422
    code = "profile_rejected"

    def __init__(self, message: str) -> None:
        """Use a sentence that says which detail to correct.

        Args:
            message: Public explanation. It must not include the password.
        """
        super().__init__(message)


class AccountSetupRequired(AppError):
    """A generated account has not completed its one-time setup form."""

    status_code = 403
    code = "account_setup_required"

    def __init__(self) -> None:
        """Tell the person to finish setup before other work."""
        super().__init__("Finish setting up this account before continuing.")


class AccountAlreadySetUp(AppError):
    """The one-time account form was already completed."""

    status_code = 409
    code = "account_already_set_up"

    def __init__(self) -> None:
        """Refuse a second setup without describing the stored details."""
        super().__init__("This account has already been set up.")


class CurrentPasswordRejected(AppError):
    """The signed-in person did not supply their current password."""

    status_code = 422
    code = "current_password_rejected"

    def __init__(self) -> None:
        """Use the current-password sentence."""
        super().__init__("The current password was not accepted.")


class UnsupportedFileType(AppError):
    """The upload is not a PDF, PNG, or JPEG."""

    status_code = 415
    code = "unsupported_file_type"

    def __init__(self) -> None:
        """Tell the person which invoice formats are accepted."""
        super().__init__("Upload a PDF, PNG, or JPEG invoice.")


class FileTooLarge(AppError):
    """The upload is larger than the configured byte limit."""

    status_code = 413
    code = "file_too_large"

    def __init__(self) -> None:
        """State the limit without repeating the file size or the path."""
        super().__init__("That file is larger than the upload limit.")


class TooManyPages(AppError):
    """The document has more pages than the configured limit."""

    status_code = 422
    code = "too_many_pages"

    def __init__(self) -> None:
        """State the page limit without the document contents."""
        super().__init__("That document has more pages than the upload limit.")


class UnreadableDocument(AppError):
    """The bytes look like a supported type but do not parse."""

    status_code = 422
    code = "unreadable_document"

    def __init__(self) -> None:
        """Ask for another file without describing the parser error."""
        super().__init__(
            "This file is unreadable or corrupt. Upload a clearer copy of the invoice."
        )


class UploadNotConfigured(AppError):
    """Upload limits or private storage are not available."""

    status_code = 503
    code = "upload_not_configured"

    def __init__(self) -> None:
        """Use a generic sentence. The storage path stays in the server log."""
        super().__init__("Invoice upload is not available.")


class StaleVersion(AppError):
    """The invoice changed after the caller read it."""

    status_code = 409
    code = "stale_version"

    def __init__(self) -> None:
        """Ask the caller to reload. The stored values are not echoed."""
        super().__init__("This invoice changed. Reload it and try again.")


class InvoiceLocked(AppError):
    """An approved invoice cannot be edited or deleted."""

    status_code = 409
    code = "invoice_locked"

    def __init__(self) -> None:
        """State that approval closed the financial record."""
        super().__init__("An approved invoice cannot be changed or deleted.")


class TransitionRejected(AppError):
    """The role, state, or validation result does not allow this action."""

    status_code = 409
    code = "transition_rejected"

    def __init__(self, message: str) -> None:
        """Use a sentence that says what the person can do next.

        Args:
            message: Public explanation. It must not include a path or a secret.
        """
        super().__init__(message)


class SafeguardSettingRejected(AppError):
    """An administrator tried to switch off a fixed safeguard."""

    status_code = 422
    code = "safeguard_fixed"

    def __init__(self) -> None:
        """Refuse the setting without naming an internal flag the client can toggle."""
        super().__init__("That control cannot be switched off.")


class RetryNotAllowed(AppError):
    """This invoice cannot be queued for extraction again."""

    status_code = 409
    code = "retry_not_allowed"

    def __init__(self) -> None:
        """Explain the refusal without the document contents."""
        super().__init__("That invoice cannot be sent for extraction again.")


class InvoiceNotFound(AppError):
    """The invoice is missing, or it is outside the caller's scope."""

    status_code = 404
    code = "invoice_not_found"

    def __init__(self) -> None:
        """Use one sentence for a missing invoice and an out-of-scope invoice."""
        super().__init__("That invoice was not found.")


class UserNotFound(AppError):
    """An admin named an account that does not exist."""

    status_code = 404
    code = "user_not_found"

    def __init__(self) -> None:
        """Use the missing-account sentence."""
        super().__init__("That account was not found.")


class StaffPinRejected(AppError):
    """The staff-deletion pin did not match. The pin is not repeated."""

    status_code = 403
    code = "staff_pin_rejected"

    def __init__(self) -> None:
        """Use one sentence for a wrong pin."""
        super().__init__("The security pin was not accepted.")


class StaffDeletionUnavailable(AppError):
    """No staff-deletion pin is configured, so deletion stays closed."""

    status_code = 403
    code = "staff_deletion_unavailable"

    def __init__(self) -> None:
        """Tell the administrator to configure deletion before using it."""
        super().__init__("Staff deletion is not available.")


class StaffDeleteRejected(AppError):
    """This account cannot be deleted. Disabling it may still be allowed."""

    status_code = 409
    code = "staff_delete_rejected"

    def __init__(self, message: str) -> None:
        """Explain the refusal without the pin or another person's invoice.

        Args:
            message: Public explanation.
        """
        super().__init__(message)


class SupplierNotFound(AppError):
    """An administrator named a supplier that does not exist."""

    status_code = 404
    code = "supplier_not_found"

    def __init__(self) -> None:
        """Use the missing-supplier sentence."""
        super().__init__("That supplier was not found.")


class PurchaseOrderRejected(AppError):
    """A purchase order cannot be stored."""

    status_code = 422
    code = "purchase_order_rejected"

    def __init__(self, message: str) -> None:
        """Explain which purchase-order detail to correct.

        Args:
            message: Public explanation.
        """
        super().__init__(message)


class CustomerNotFound(AppError):
    """An administrator named a customer that does not exist."""

    status_code = 404
    code = "customer_not_found"

    def __init__(self) -> None:
        """Use the missing-customer sentence."""
        super().__init__("That customer was not found.")


class CustomerRejected(AppError):
    """A customer cannot be stored."""

    status_code = 422
    code = "customer_rejected"

    def __init__(self, message: str) -> None:
        """Explain which customer detail to correct.

        Args:
            message: Public explanation.
        """
        super().__init__(message)


class SupplierRejected(AppError):
    """A supplier name or alias cannot be stored."""

    status_code = 422
    code = "supplier_rejected"

    def __init__(self, message: str) -> None:
        """Explain which supplier detail to correct.

        Args:
            message: Public explanation.
        """
        super().__init__(message)

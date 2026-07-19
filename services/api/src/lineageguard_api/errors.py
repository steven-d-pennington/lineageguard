class LineageGuardError(Exception):
    """Base class for expected application errors."""


class UnsupportedMigrationError(LineageGuardError):
    pass


class AmbiguousAssetError(LineageGuardError):
    pass


class AssetNotFoundError(LineageGuardError):
    """Raised when a selected asset URN does not exist in the configured source."""


class IntegrationUnavailableError(LineageGuardError):
    pass


class AssessmentNotFoundError(LineageGuardError):
    pass


class ExplicitConfirmationRequiredError(LineageGuardError):
    pass


class StalePublicationPreviewError(LineageGuardError):
    pass

class LineageGuardError(Exception):
    """Base class for expected application errors."""


class UnsupportedMigrationError(LineageGuardError):
    pass


class AmbiguousAssetError(LineageGuardError):
    pass


class IntegrationUnavailableError(LineageGuardError):
    pass

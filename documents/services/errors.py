class ServiceError(Exception):
    """A user-facing failure of a document action (message is already translated)."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.message = str(message)
        self.status = status

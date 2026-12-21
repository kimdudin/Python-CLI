class AppError(Exception):
    """사용자에게 원인과 해결 힌트를 보여주는 예외."""

    def __init__(self, message: str, hint: str = "", code: int = 1) -> None:
        super().__init__(message)
        self.hint = hint
        self.code = code

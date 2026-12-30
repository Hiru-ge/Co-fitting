class RecipeError(Exception):
    """レシピ操作を続けられないときの例外。HTTPレスポンスへの変換はビューで行う"""

    def __init__(self, error_type, message, status_code=400, details=None):
        super().__init__(message)
        self.error_type = error_type
        self.message = message
        self.status_code = status_code
        self.details = details

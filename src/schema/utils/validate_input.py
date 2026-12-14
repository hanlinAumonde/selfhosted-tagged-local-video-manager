from src.errors import InputValidationError


def validate_input(input, logger, name: str):
    """
    Validate the input data and return the validated object.

    :param input: The input data, typically a Strawberry input type which contains a `to_pydantic` method.
    :type input: Any
    :param logger: The `loguru` logger instance to log validation errors.
    :type logger: Logger
    :param name: The name of the input field for error reporting.
    :type name: str
    """
    try:
        return input.to_pydantic()
    except Exception as e:
        logger.exception(f"Input validation error: {e}")
        raise InputValidationError(field=name, issue="Invalid input data")
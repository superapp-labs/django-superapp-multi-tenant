# converters.py
from django.urls import register_converter


class IntOrStrConverter:
    regex = "[0-9a-zA-Z]+"  # Allows both digits and alphabetic characters

    def to_python(self, value):
        # You can further process the value if needed
        if value.isdigit():
            return int(value)
        return value

    def to_url(self, value):
        return str(value)


# Register the converter
register_converter(IntOrStrConverter, "int_or_str")

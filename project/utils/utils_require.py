from functools import wraps
import json
from django.http import HttpRequest

from utils.utils_request import request_failed

MAX_CHAR_LENGTH = 255

# A decorator function for processing `require` in view function.
class CheckRequire:
    def __init__(self, func) -> None:
        self.func = func

    def __call__(self, req: HttpRequest, *args, **kwargs):
        # Initialize json_data to an empty dict
        req.json_data = {}
        try:
            # Only parse body for methods that typically have one
            if req.method in ['POST', 'PUT', 'PATCH']:
                if req.body:
                    req.json_data = json.loads(req.body.decode('utf-8'))
            
            return self.func(req, *args, **kwargs)
        except json.JSONDecodeError:
            return request_failed(-2, "Invalid JSON format")
        except Exception as e:
            # This will catch errors from the `require` function if a key is missing
            return request_failed(-2, str(e))


# Here err_code == -2 denotes "Error in request body"
# And err_code == -1 denotes "Error in request URL parsing"
def require(body: dict, key: str, type: str, default=None, err_msg=None):
    if key not in body:
        if default is not None:
            return default
        raise ValueError(err_msg or f"'{key}' is required")
    
    val = body[key]
    
    err_msg = f"Invalid parameters. Expected `{key}` to be `{type}` type."\
                if err_msg is None else err_msg
    
    if type == "int":
        try:
            return int(val)
        except (ValueError, TypeError):
            raise ValueError(err_msg) # 改为 ValueError
    
    elif type == "float":
        try:
            return float(val)
        except (ValueError, TypeError):
            raise ValueError(err_msg) # 改为 ValueError
    
    elif type == "string":
        return str(val) # str() 不太可能失败，但保持一致
    
    elif type == "list":
        if not isinstance(val, list):
            raise ValueError(err_msg) # 改为 ValueError
        return val

    else:
        raise NotImplementedError(f"Type `{type}` not implemented.")
"""Checks recorded App Store Connect request bodies against Apple's OpenAPI spec.

Usage: python3 -I check-asc-payloads.py <openapi.oas.json> <requests.json>
requests.json is a list of {"method": "post" | "patch", "path": "v1/...", "body": {...}}, as a fake client records
them. Reports every missing required field, unknown field and value outside an enum; exits 1 if there is any.
"""
import json
import re
import sys

spec = json.load(open(sys.argv[1]))
requests = json.load(open(sys.argv[2]))
schemas = spec["components"]["schemas"]
routes = [(re.compile("^" + re.sub(r"\{[^/]+\}", "[^/]+", p) + "$"), p) for p in spec["paths"]]


def resolve(schema):
    while "$ref" in schema:
        schema = schemas[schema["$ref"].split("/")[-1]]
    return schema


def check(value, schema, at, errors):
    schema = resolve(schema)
    options = schema.get("oneOf") or schema.get("anyOf")
    if options:
        trials = []
        for option in options:
            trial = []
            check(value, option, at, trial)
            trials.append(trial)
        if all(trials):
            errors.append(f"{at}: matches no option: {min(trials, key=len)}")
        return
    kind = schema.get("type")
    if value is None:
        if kind and not schema.get("nullable"):
            errors.append(f"{at}: null not allowed")
        return
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{at}: {value!r} not in {schema['enum']}")
    if kind == "object" or "properties" in schema:
        if not isinstance(value, dict):
            errors.append(f"{at}: not an object")
            return
        properties = schema.get("properties", {})
        errors.extend(f"{at}: missing {name}" for name in schema.get("required", []) if name not in value)
        for name, item in value.items():
            if name in properties:
                check(item, properties[name], f"{at}.{name}", errors)
            elif properties:
                errors.append(f"{at}: unknown {name}")
    elif kind == "array":
        if not isinstance(value, list):
            errors.append(f"{at}: not an array")
            return
        for index, item in enumerate(value):
            check(item, schema["items"], f"{at}[{index}]", errors)
    elif kind == "string" and not isinstance(value, str):
        errors.append(f"{at}: not a string")
    elif kind == "integer" and not (isinstance(value, int) and not isinstance(value, bool)):
        errors.append(f"{at}: not an integer")
    elif kind == "boolean" and not isinstance(value, bool):
        errors.append(f"{at}: not a boolean")


errors = []
for request in requests:
    path = "/" + request["path"].split("?")[0].lstrip("/")
    route = next((p for pattern, p in routes if pattern.match(path)), None)
    method = request.get("method", "post")
    if route is None or method not in spec["paths"][route]:
        errors.append(f"{method.upper()} {path}: not in the spec")
        continue
    schema = spec["paths"][route][method]["requestBody"]["content"]["application/json"]["schema"]
    check(request["body"], schema, f"{method.upper()} {path}", errors)
print("\n".join(errors))
print(f"checked {len(requests)} requests, {len(errors)} errors")
sys.exit(1 if errors else 0)

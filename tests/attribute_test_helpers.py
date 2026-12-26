"""Load real pure attribute helpers without installing Home Assistant."""

import ast
from datetime import UTC, datetime
from pathlib import Path
import re


def load_attribute_helpers():
    path = Path(__file__).parents[1] / "custom_components/wiser/helpers.py"
    tree = ast.parse(path.read_text())
    functions = {
        "normalize_wiser_enum",
        "normalize_wiser_attributes",
        "get_schedule_change_date",
    }
    nodes = [
        node
        for node in tree.body
        if (isinstance(node, ast.FunctionDef) and node.name in functions)
        or (
            isinstance(node, ast.Assign)
            and any(
                isinstance(target, ast.Name) and target.id.startswith("_WISER_")
                for target in node.targets
            )
        )
    ]
    namespace = {"re": re, "UTC": UTC, "datetime": datetime}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), "exec"), namespace)
    return {key: namespace[key] for key in functions}

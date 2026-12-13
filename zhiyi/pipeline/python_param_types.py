import ast


def annotation_blocked(annotation):
    try:
        tree = ast.parse(annotation, mode="eval")
    except SyntaxError:
        return False
    nodes = list(ast.walk(tree.body))
    found = {ast.unparse(n) for n in nodes} | {getattr(n, "attr", "") for n in nodes}
    return not found.isdisjoint({"date", "datetime", "Path", "re.Pattern"})


def python_param_types(params):
    source = f"def _f({params}):\n    pass\n"
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    args = tree.body[0].args
    result = []
    for a in filter(None, [*args.posonlyargs, *args.args, args.vararg, *args.kwonlyargs, args.kwarg]):
        if a.annotation is None:
            continue
        text = ast.unparse(a.annotation)
        if annotation_blocked(text):
            result.append({"param": a.arg, "annotation": text})
    return result

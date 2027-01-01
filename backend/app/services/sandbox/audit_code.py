"""学生代码危险调用轻量 AST 扫描（仅记录审计，不阻断正常代码）。"""
import ast

DANGEROUS_MODULES = {"socket", "subprocess", "requests", "urllib", "http", "ftplib", "shutil"}
DANGEROUS_CALLS = {"os.system", "os.popen", "os.execv", "os.execve", "os.spawnv", "eval", "exec", "__import__"}


def detect_suspicious_code(code: str) -> list[str]:
    """返回检测到的危险导入/调用标记列表，解析失败返回空列表。"""
    flags: list[str] = []
    try:
        tree = ast.parse(code or "")
    except SyntaxError:
        return flags
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                if root in DANGEROUS_MODULES:
                    flags.append(f"import:{alias.name}")
        elif isinstance(node, ast.ImportFrom):
            if node.module and node.module.split(".")[0] in DANGEROUS_MODULES:
                flags.append(f"from:{node.module}")
        elif isinstance(node, ast.Call):
            func = node.func
            name = ""
            if isinstance(func, ast.Attribute):
                if isinstance(func.value, ast.Name):
                    name = f"{func.value.id}.{func.attr}"
                else:
                    name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            if name in DANGEROUS_CALLS:
                flags.append(f"call:{name}")
    return sorted(set(flags))

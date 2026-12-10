"""Statically check PostgreSQL SQL files for unsafe schema operations."""

import argparse
import re
from pathlib import Path

from pglast import ast, parse_sql
from pglast.enums import AlterTableType, RoleSpecType
from pglast.parser import ParseError
from pglast.visitors import Visitor

RESTRICT = re.compile(r"\A(?:--[^\n]*\n|\n)*\\restrict ([A-Za-z0-9]+)\n")
UNRESTRICT = re.compile(r"^\\unrestrict ([A-Za-z0-9]+)\n*\Z", re.MULTILINE)

CLUSTER_CHANGES = (
    ast.AlterRoleStmt, ast.AlterRoleSetStmt, ast.AlterSystemStmt,
    ast.CreatedbStmt, ast.CreateRoleStmt, ast.DropdbStmt, ast.DropRoleStmt,
)
DISABLED_PROTECTIONS = {
    AlterTableType.AT_DisableRowSecurity,
    AlterTableType.AT_NoForceRowSecurity,
    AlterTableType.AT_DisableTrig,
    AlterTableType.AT_DisableTrigAll,
    AlterTableType.AT_DisableTrigUser,
    AlterTableType.AT_DisableRule,
}


def dump_statements(sql: str) -> str:
    """Unwrap only the paired psql guards at the boundaries of a pg_dump."""
    opening = RESTRICT.match(sql)
    closing = UNRESTRICT.search(sql)
    if opening and closing and opening[1] == closing[1]:
        return sql[opening.end():closing.start()]
    return sql


class SecurityReview(Visitor):
    def __init__(self) -> None:
        super().__init__()
        self.findings: set[str] = set()

    def visit(self, ancestors, node) -> None:
        if isinstance(node, CLUSTER_CHANGES):
            self.findings.add("cluster and role changes are outside the application schema")
        elif isinstance(node, ast.DoStmt):
            self.findings.add("anonymous procedural SQL cannot be reviewed as schema SQL")
        elif isinstance(node, ast.GrantRoleStmt) and node.is_grant:
            self.findings.add("role membership grants require separate administration")
        elif isinstance(node, ast.VariableSetStmt) and node.name == "session_replication_role":
            self.findings.add("session_replication_role can bypass triggers and constraints")

    def visit_GrantStmt(self, ancestors, node: ast.GrantStmt) -> None:
        if node.is_grant and (
            node.grant_option or any(role.roletype == RoleSpecType.ROLESPEC_PUBLIC for role in node.grantees or ())
        ):
            self.findings.add("GRANT to PUBLIC or WITH GRANT OPTION is forbidden")

    def visit_AlterTableCmd(self, ancestors, node: ast.AlterTableCmd) -> None:
        if node.subtype in DISABLED_PROTECTIONS:
            self.findings.add("ALTER TABLE weakens row security, triggers, or rules")

    def visit_CopyStmt(self, ancestors, node: ast.CopyStmt) -> None:
        if node.is_program or node.filename is not None:
            self.findings.add("server-side COPY can access files or start external processes")

    def visit_DefElem(self, ancestors, node: ast.DefElem) -> None:
        if node.defname == "security" and isinstance(node.arg, ast.Boolean) and node.arg.boolval:
            self.findings.add("SECURITY DEFINER is forbidden in application SQL")


def inspect(path: Path) -> list[str]:
    if path.is_symlink():
        return ["symbolic links are not SQL files"]
    try:
        sql = path.read_text(encoding="utf-8")
        statements = parse_sql(dump_statements(sql))
    except (OSError, UnicodeError):
        return ["could not read UTF-8 SQL"]
    except ParseError:
        return ["invalid PostgreSQL SQL or unsupported psql command"]

    review = SecurityReview()
    review(statements)
    return sorted(review.findings)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="SQL file or directory with SQL files")
    root = parser.parse_args().path
    files = sorted(root.rglob("*.sql")) if root.is_dir() else [root]
    if not files:
        print("SQL security check failed: no SQL files found")
        return 1

    passed = True
    for path in files:
        for finding in inspect(path):
            passed = False
            print(f"{path}: {finding}")
    if passed:
        print(f"SQL security check passed: {len(files)} file(s)")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.core.config import Settings


class MySQLUnavailableError(RuntimeError):
    pass


class MySQLDatabase:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._connector = None

    def ensure_schema(self) -> None:
        sql_file = Path(self.settings.mysql_init_sql_path)
        if not sql_file.exists():
            raise MySQLUnavailableError(f"MySQL 初始化脚本不存在: {sql_file}")

        conn = self.connect(with_database=False)
        try:
            cursor = conn.cursor()
            for statement in self._split_sql(sql_file.read_text(encoding="utf-8")):
                cursor.execute(statement)
            conn.commit()
            cursor.close()
        finally:
            conn.close()

    def connect(self, with_database: bool = True):
        connector = self._get_connector()
        kwargs: dict[str, Any] = {
            "host": self.settings.mysql_host,
            "port": self.settings.mysql_port,
            "user": self.settings.mysql_user,
            "password": self.settings.mysql_password,
            "autocommit": False,
            "use_pure": True,
            "connection_timeout": self.settings.mysql_connect_timeout,
            "charset": "utf8mb4",
        }
        if with_database:
            kwargs["database"] = self.settings.mysql_database
        return connector.connect(**kwargs)

    def json_dumps(self, value: Any) -> str:
        return json.dumps(value, ensure_ascii=False, default=str)

    def _get_connector(self):
        if self._connector is None:
            try:
                import mysql.connector  # type: ignore
            except ImportError as exc:  # pragma: no cover - 依赖缺失分支
                raise MySQLUnavailableError("未安装 mysql-connector-python，无法启用 MySQL 仓储") from exc
            self._connector = mysql.connector
        return self._connector

    def _split_sql(self, sql_text: str) -> list[str]:
        statements: list[str] = []
        current: list[str] = []
        for line in sql_text.splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("--"):
                continue
            current.append(line)
            if stripped.endswith(";"):
                statement = "\n".join(current).strip()
                if statement.endswith(";"):
                    statement = statement[:-1]
                if statement:
                    statements.append(statement)
                current = []
        tail = "\n".join(current).strip()
        if tail:
            statements.append(tail)
        return statements

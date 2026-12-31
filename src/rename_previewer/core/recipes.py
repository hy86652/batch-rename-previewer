"""保存常用的规则组合。只记录规则本身，不记录任何文件。"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import fields, replace
from enum import StrEnum
from pathlib import Path

from .rules import DATE_FORMATS, RULE_TYPES, AddDate, Rule

_TYPES = {kind.__name__: kind for kind in RULE_TYPES}


class RecipesDamaged(Exception):
    """方案文件读不懂。此时不能保存，否则会盖掉原来的内容。"""


def _to_json(rule: Rule) -> dict:
    return {"type": type(rule).__name__, **{f.name: getattr(rule, f.name) for f in fields(rule)}}


def _from_json(stored: dict) -> Rule:
    kind = _TYPES[stored["type"]]
    values = {}
    for field in fields(kind):
        if field.name in stored:
            wanted = type(field.default)
            value = stored[field.name]
            # 枚举以文字保存；其余类型必须原样相符
            values[field.name] = wanted(value) if issubclass(wanted, StrEnum) else value
            if type(values[field.name]) is not wanted:
                raise ValueError(field.name)
    rule = kind(**values)
    if isinstance(rule, AddDate) and rule.format not in DATE_FORMATS:
        raise ValueError(rule.format)
    return rule


class RecipeStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> dict[str, list[Rule]]:
        """{方案名: 规则}。文件不存在时为空；读不懂时抛出 RecipesDamaged。"""
        try:
            stored = json.loads(self.path.read_text(encoding="utf-8"))
            return {str(name): [_from_json(r) for r in rules] for name, rules in stored.items()}
        except FileNotFoundError:
            return {}
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise RecipesDamaged from error

    def save(self, name: str, rules: Sequence[Rule]) -> None:
        if not any(rule.enabled for rule in rules):
            # 改名成功后规则会自动停用，这时保存的仍应是能用的方案
            rules = [replace(rule, enabled=True) for rule in rules]
        self._write({**self.load(), name: list(rules)})

    def delete(self, name: str) -> None:
        recipes = self.load()
        recipes.pop(name, None)
        self._write(recipes)

    def _write(self, recipes: dict[str, list[Rule]]) -> None:
        data = {name: [_to_json(rule) for rule in rules] for name, rules in recipes.items()}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        # 先写完整的新文件再替换，中途出错也不会弄坏已有的方案
        fresh = self.path.with_suffix(".tmp")
        fresh.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(fresh, self.path)

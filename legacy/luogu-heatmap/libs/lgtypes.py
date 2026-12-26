"""
lgtools 类型
"""

from typing import Literal

TimestampInt = int
ProblemIdStr = str
ProblemsDict = dict[ProblemIdStr, dict[Literal["title", "difficulty", "type"], str | int]]
NameColorStr = Literal["Gray", "Blue", "Green", "Orange", "Red", "Purple", "Cheater"]

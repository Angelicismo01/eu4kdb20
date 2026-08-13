"""Tolerant Clausewitz/EU4 script lexer, parser, and AST utilities."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator


@dataclass(frozen=True)
class ParseIssue:
    message: str
    line: int
    column: int


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    line: int
    column: int


@dataclass
class Scalar:
    value: str
    line: int
    column: int
    quoted: bool = False


@dataclass
class Assignment:
    key: str
    operator: str
    value: "Scalar | Block"
    line: int
    column: int


@dataclass
class Block:
    items: list["Assignment | Scalar"] = field(default_factory=list)
    line: int = 1
    column: int = 1
    end_line: int | None = None

    def assignments(self, key: str | None = None) -> Iterator[Assignment]:
        for item in self.items:
            if isinstance(item, Assignment) and (key is None or item.key.casefold() == key.casefold()):
                yield item

    def first_scalar(self, key: str) -> str | None:
        for item in self.assignments(key):
            if isinstance(item.value, Scalar):
                return item.value.value
        return None


@dataclass(frozen=True)
class ParseResult:
    root: Block
    issues: tuple[ParseIssue, ...]


OPERATORS = {"=", "==", "!=", "<", ">", "<=", ">="}


def lex(text: str) -> tuple[list[Token], list[ParseIssue]]:
    tokens: list[Token] = []
    issues: list[ParseIssue] = []
    index = 0
    line = column = 1
    length = len(text)
    while index < length:
        char = text[index]
        if char in " \t\r":
            index += 1
            column += 1
            continue
        if char == "\n":
            index += 1
            line += 1
            column = 1
            continue
        if char == "#":
            while index < length and text[index] != "\n":
                index += 1
                column += 1
            continue
        if char in "{}":
            tokens.append(Token(char, char, line, column))
            index += 1
            column += 1
            continue
        if char in "=!<>":
            start = column
            value = char
            index += 1
            column += 1
            if index < length and text[index] == "=":
                value += "="
                index += 1
                column += 1
            tokens.append(Token("OP", value, line, start))
            continue
        if char == '"':
            start_line, start_column = line, column
            index += 1
            column += 1
            value: list[str] = []
            escaped = False
            closed = False
            while index < length:
                current = text[index]
                if escaped:
                    value.append("\\" + current)
                    escaped = False
                elif current == "\\":
                    escaped = True
                elif current == '"':
                    closed = True
                    index += 1
                    column += 1
                    break
                elif current == "\n":
                    issues.append(ParseIssue("unterminated quoted string", start_line, start_column))
                    break
                else:
                    value.append(current)
                index += 1
                column += 1
            if not closed and index >= length:
                issues.append(ParseIssue("unterminated quoted string", start_line, start_column))
            tokens.append(Token("STRING", "".join(value), start_line, start_column))
            continue
        start = index
        start_column = column
        while index < length and text[index] not in " \t\r\n{}=<>!#\"":
            index += 1
            column += 1
        if start == index:
            issues.append(ParseIssue(f"unexpected character {char!r}", line, column))
            index += 1
            column += 1
        else:
            tokens.append(Token("ATOM", text[start:index], line, start_column))
    tokens.append(Token("EOF", "", line, column))
    return tokens, issues


class _Parser:
    def __init__(self, tokens: list[Token], issues: list[ParseIssue]):
        self.tokens = tokens
        self.issues = issues
        self.position = 0

    @property
    def current(self) -> Token:
        return self.tokens[self.position]

    def advance(self) -> Token:
        token = self.current
        if token.kind != "EOF":
            self.position += 1
        return token

    def block(self, *, nested: bool = False) -> Block:
        start = self.current
        result = Block(line=start.line, column=start.column)
        while self.current.kind != "EOF" and self.current.kind != "}":
            token = self.advance()
            if token.kind == "{":
                self.issues.append(ParseIssue("unexpected opening brace without assignment", token.line, token.column))
                result.items.append(self.block(nested=True))
                continue
            if token.kind not in {"ATOM", "STRING"}:
                self.issues.append(ParseIssue(f"expected key or value, found {token.value!r}", token.line, token.column))
                continue
            if self.current.kind == "OP":
                operator = self.advance()
                if operator.value not in OPERATORS:
                    self.issues.append(ParseIssue(f"unsupported operator {operator.value!r}", operator.line, operator.column))
                value_token = self.current
                if value_token.kind == "{":
                    self.advance()
                    value: Scalar | Block = self.block(nested=True)
                elif value_token.kind in {"ATOM", "STRING"}:
                    self.advance()
                    value = Scalar(value_token.value, value_token.line, value_token.column, value_token.kind == "STRING")
                else:
                    self.issues.append(ParseIssue(f"missing value for {token.value}", operator.line, operator.column))
                    value = Scalar("", operator.line, operator.column)
                result.items.append(Assignment(token.value, operator.value, value, token.line, token.column))
            else:
                result.items.append(Scalar(token.value, token.line, token.column, token.kind == "STRING"))
                if not nested:
                    self.issues.append(ParseIssue("bare value at top level; expected an assignment", token.line, token.column))
        if nested and self.current.kind == "}":
            closing = self.advance()
            result.end_line = closing.line
        elif not nested and self.current.kind == "}":
            token = self.advance()
            self.issues.append(ParseIssue("unexpected closing brace", token.line, token.column))
        elif nested:
            self.issues.append(ParseIssue("unclosed block", result.line, result.column))
        return result


def parse(text: str) -> ParseResult:
    tokens, issues = lex(text)
    parser = _Parser(tokens, issues)
    root = parser.block()
    return ParseResult(root, tuple(parser.issues))


def decode_script_bytes(raw: bytes) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        # EU4 script files commonly use Windows-1252; localisation has its
        # own UTF-8-BOM parser and does not pass through this fallback.
        return raw.decode("cp1252", errors="replace")


def parse_file(path: Path) -> ParseResult:
    return parse(decode_script_bytes(path.read_bytes()))


def walk(block: Block, ancestors: tuple[Assignment, ...] = ()) -> Iterator[tuple[Assignment, tuple[Assignment, ...]]]:
    for item in block.items:
        if not isinstance(item, Assignment):
            continue
        yield item, ancestors
        if isinstance(item.value, Block):
            yield from walk(item.value, ancestors + (item,))

"""Kecil, a small language made up for the interpreter job: its rules and the reference interpreter."""

SPEC = r"""Kecil is a small language. Write an interpreter for it.

Values: integers of any size, booleans, functions.

Statements:
  let NAME = EXPR;        declares NAME in the current scope. Declaring a name twice in one scope is the
                          error "redeclared".
  NAME = EXPR;            assigns to the nearest enclosing declaration of NAME.
  print EXPR;             prints an integer in decimal, or true / false. Printing a function is the error "type".
  if EXPR { ... } else if EXPR { ... } else { ... }     (both else parts optional)
  while EXPR { ... }      break; and continue; work as usual
  fn NAME(P1, P2) { ... } declares a function under NAME in the current scope, like let
  return EXPR;            or  return;   (returns 0). A function that ends without return returns 0.
  EXPR;                   an expression on its own, such as a call

# starts a comment that runs to the end of the line.

Expressions, from the loosest to the tightest binding:
  or
  and
  not
  ==  !=  <  <=  >  >=     (they do not chain)
  +  -
  *  /  %
  unary -
  calls: f(a, b), and the result of a call can be called again: make()(1)
Parentheses group. and / or evaluate the right side only when needed.

Types: + - * / % and unary - and < <= > >= take integers. == and != take two integers or two booleans.
and, or, not, and the conditions of if and while take booleans. Anything else is the error "type".
/ rounds toward zero, and a % b equals a - (a / b) * b. Dividing or taking % by zero is the error "div0".

Scopes: every { } block is a new scope, and each turn of a while loop gets a fresh one. Functions are
closures: a body sees the variables of the place where the function was declared, by reference, as
they are when the body runs. Arguments are evaluated left to right, after the function expression.
Calling something that is not a function is "type"; a wrong number of arguments is "arity". Reading or
assigning a name that is not declared is "undefined".

On a runtime error, keep what was printed, add one line "error: CODE" and stop. Programs in the tests
have no syntax errors and recurse at most 200 deep."""

import re

TOKEN = re.compile(r"\s+|#[^\n]*|(\d+)|([A-Za-z_]\w*)|(==|!=|<=|>=|[-+*/%<>=(){};,])")


class Fail(Exception):
    pass


class Break(Exception):
    pass


class Continue(Exception):
    pass


class Return(Exception):
    def __init__(self, value):
        self.value = value


def tokens(src):
    out, at = [], 0
    while at < len(src):
        m = TOKEN.match(src, at)
        if not m:
            raise ValueError(f"bad character at {at}")
        at = m.end()
        if m.group(1):
            out.append(("int", int(m.group(1))))
        elif m.group(2):
            out.append(("name", m.group(2)))
        elif m.group(3):
            out.append(("op", m.group(3)))
    out.append(("end", None))
    return out


class Parser:
    def __init__(self, src):
        self.t, self.i = tokens(src), 0

    def peek(self):
        return self.t[self.i][1]

    def take(self, want=None):
        kind, value = self.t[self.i]
        if want is not None and value != want:
            raise ValueError(f"expected {want}, got {value}")
        self.i += 1
        return value

    def block(self):
        self.take("{")
        body = []
        while self.peek() != "}":
            body.append(self.statement())
        self.take("}")
        return body

    def statement(self):
        word = self.peek()
        if word == "let":
            self.take()
            name = self.take()
            self.take("=")
            node = ("let", name, self.expr())
        elif word == "print":
            self.take()
            node = ("print", self.expr())
        elif word == "if":
            self.take()
            cond, then, other = self.expr(), self.block(), []
            if self.peek() == "else":
                self.take()
                other = [self.statement()] if self.peek() == "if" else self.block()
            return ("if", cond, then, other)
        elif word == "while":
            self.take()
            return ("while", self.expr(), self.block())
        elif word == "fn":
            self.take()
            name = self.take()
            self.take("(")
            params = []
            while self.peek() != ")":
                params.append(self.take())
                if self.peek() == ",":
                    self.take()
            self.take(")")
            return ("fn", name, params, self.block())
        elif word in ("break", "continue"):
            self.take()
            node = (word,)
        elif word == "return":
            self.take()
            node = ("return", None if self.peek() == ";" else self.expr())
        elif self.t[self.i][0] == "name" and self.t[self.i + 1] == ("op", "="):
            name = self.take()
            self.take("=")
            node = ("set", name, self.expr())
        else:
            node = ("expr", self.expr())
        self.take(";")
        return node

    def expr(self):
        left = self.conjunction()
        while self.peek() == "or":
            self.take()
            left = ("or", left, self.conjunction())
        return left

    def conjunction(self):
        left = self.negation()
        while self.peek() == "and":
            self.take()
            left = ("and", left, self.negation())
        return left

    def negation(self):
        if self.peek() == "not":
            self.take()
            return ("not", self.negation())
        return self.comparison()

    def comparison(self):
        left = self.sum()
        if self.peek() in ("==", "!=", "<", "<=", ">", ">="):
            op = self.take()
            return ("bin", op, left, self.sum())
        return left

    def sum(self):
        left = self.term()
        while self.peek() in ("+", "-"):
            op = self.take()
            left = ("bin", op, left, self.term())
        return left

    def term(self):
        left = self.unary()
        while self.peek() in ("*", "/", "%"):
            op = self.take()
            left = ("bin", op, left, self.unary())
        return left

    def unary(self):
        if self.peek() == "-":
            self.take()
            return ("neg", self.unary())
        node = self.atom()
        while self.peek() == "(":
            self.take()
            args = []
            while self.peek() != ")":
                args.append(self.expr())
                if self.peek() == ",":
                    self.take()
            self.take(")")
            node = ("call", node, args)
        return node

    def atom(self):
        kind, value = self.t[self.i]
        self.i += 1
        if kind == "int":
            return ("lit", value)
        if value in ("true", "false"):
            return ("lit", value == "true")
        if value == "(":
            node = self.expr()
            self.take(")")
            return node
        return ("var", value)


class Scope:
    def __init__(self, parent=None):
        self.vars, self.parent = {}, parent

    def find(self, name):
        scope = self
        while scope and name not in scope.vars:
            scope = scope.parent
        if not scope:
            raise Fail("undefined")
        return scope.vars

    def declare(self, name, value):
        if name in self.vars:
            raise Fail("redeclared")
        self.vars[name] = value


def whole(v):
    if type(v) is not int:
        raise Fail("type")
    return v


def truth(v):
    if type(v) is not bool:
        raise Fail("type")
    return v


def value(node, scope, out):
    kind = node[0]
    if kind == "lit":
        return node[1]
    if kind == "var":
        return scope.find(node[1])[node[1]]
    if kind == "neg":
        return -whole(value(node[1], scope, out))
    if kind == "not":
        return not truth(value(node[1], scope, out))
    if kind == "and":
        return truth(value(node[1], scope, out)) and truth(value(node[2], scope, out))
    if kind == "or":
        return truth(value(node[1], scope, out)) or truth(value(node[2], scope, out))
    if kind == "call":
        f = value(node[1], scope, out)
        args = [value(a, scope, out) for a in node[2]]
        if not isinstance(f, tuple):
            raise Fail("type")
        params, body, home = f
        if len(args) != len(params):
            raise Fail("arity")
        inner = Scope(home)
        inner.vars.update(zip(params, args))
        try:
            run_block(body, inner, out)
        except Return as r:
            return r.value
        return 0
    op, a, b = node[1], value(node[2], scope, out), value(node[3], scope, out)
    if op in ("==", "!="):
        if type(a) is not type(b) or isinstance(a, tuple):
            raise Fail("type")
        return (a == b) == (op == "==")
    whole(a), whole(b)
    if op in ("/", "%"):
        if b == 0:
            raise Fail("div0")
        q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1)
        return q if op == "/" else a - q * b
    return {"+": lambda: a + b, "-": lambda: a - b, "*": lambda: a * b, "<": lambda: a < b,
            "<=": lambda: a <= b, ">": lambda: a > b, ">=": lambda: a >= b}[op]()


def run_block(body, scope, out):
    for node in body:
        kind = node[0]
        if kind == "let":
            scope.declare(node[1], value(node[2], scope, out))
        elif kind == "set":
            v = value(node[2], scope, out)
            scope.find(node[1])[node[1]] = v
        elif kind == "print":
            v = value(node[1], scope, out)
            if isinstance(v, tuple):
                raise Fail("type")
            out.append(str(v).lower() if isinstance(v, bool) else str(v))
        elif kind == "expr":
            value(node[1], scope, out)
        elif kind == "fn":
            scope.declare(node[1], (node[2], node[3], scope))
        elif kind == "if":
            run_block(node[2] if truth(value(node[1], scope, out)) else node[3], Scope(scope), out)
        elif kind == "while":
            while truth(value(node[1], scope, out)):
                try:
                    run_block(node[2], Scope(scope), out)
                except Break:
                    break
                except Continue:
                    continue
        elif kind == "break":
            raise Break()
        elif kind == "continue":
            raise Continue()
        else:
            raise Return(0 if node[1] is None else value(node[1], scope, out))


def run(program):
    parser, body = Parser(program), []
    while parser.peek() is not None:
        body.append(parser.statement())
    out = []
    try:
        run_block(body, Scope(), out)
    except Fail as e:
        out.append(f"error: {e}")
    return "".join(line + "\n" for line in out)

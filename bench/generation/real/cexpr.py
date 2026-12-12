"""Screen A: complex Fortran expressions written as real arithmetic on separate real and imaginary parts.

The lane routines keep real and imaginary parts in separate arrays, so that four lanes fill one AVX2 register. Each
complex operation is written out the way GCC lowers it for Fortran (tree-complex.cc, -fcx-fortran-rules). GCC honours
signed zeros by default, so it treats no constant part as zero: a real operand becomes (r, 0.0), CI is (0.0, 1.0), and
every product is the full one. A test with infinities shows this: (1, 0) times (1, Inf) gives (NaN, Inf) in GCC.
  a + b, a - b   (ar + br, ai + bi), (ar - br, ai - bi)
  a * b          (ar*br - ai*bi, ar*bi + ai*br)
  -a             (-ar, -ai)
  CONJG(a)       (ar, -ai)
Supported: + - * and parentheses, real and complex literals, CI, scalars and array elements. Anything else is refused.
"""
import re

TOKEN = re.compile(r"\s*(?:(?P<cplx>\(\s*[-+]?[\d.]+D[-+]?\d+\s*,\s*[-+]?[\d.]+D[-+]?\d+\s*\))|"
                   r"(?P<num>\d+\.\d*D[-+]?\d+|\d+\.\d*|\d+)|(?P<name>[A-Za-z_]\w*)|(?P<op>[-+*/(),]))")


def tokens(s):
    pos, out = 0, []
    s = s.strip()
    while pos < len(s):
        m = TOKEN.match(s, pos)
        if not m:
            raise ValueError("cannot read %r" % s[pos:pos + 20])
        kind = m.lastgroup
        out.append((kind, m.group(kind).replace(" ", "")))
        pos = m.end()
    return out


class Compiler:
    """resolve(name, index text) -> (re, im) strings for a variable reference, or raises.
    Emitted statements go to self.code; temporaries are named <prefix>R<n>, <prefix>I<n>."""

    def __init__(self, resolve, prefix="Q"):
        self.resolve, self.prefix, self.code, self.n = resolve, prefix, [], 0

    def temp(self, re_, im_):
        """Store both parts of a value in temporaries."""
        self.n += 1
        r, i = "%sR%d" % (self.prefix, self.n), "%sI%d" % (self.prefix, self.n)
        self.code.append("%s = %s" % (r, re_))
        self.code.append("%s = %s" % (i, im_))
        return r, i

    def compile(self, text):
        self.toks, self.k = tokens(text), 0
        v = self.expr()
        if self.k != len(self.toks):
            raise ValueError("trailing tokens in %r" % text)
        return v

    def peek(self):
        return self.toks[self.k] if self.k < len(self.toks) else (None, None)

    def take(self, want=None):
        t = self.toks[self.k]
        if want is not None and t[1] != want:
            raise ValueError("expected %s, found %s" % (want, t[1]))
        self.k += 1
        return t

    def expr(self):
        sign = None
        if self.peek()[1] in ("+", "-"):
            sign = self.take()[1]
        v = self.term()
        if sign == "-":
            v = self.neg(v)
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            w = self.term()
            v = self.add(v, w, op)
        return v

    def term(self):
        v = self.primary()
        while self.peek()[1] == "*":
            self.take()
            v = self.mul(v, self.primary())
        if self.peek()[1] in ("/",):
            raise ValueError("division is not supported")
        return v

    def primary(self):
        kind, s = self.peek()
        if kind == "cplx":
            self.take()
            a, b = s[1:-1].split(",")
            return ("(%s)" % a, "(%s)" % b)
        if kind == "num":
            self.take()
            return (s, "0D0")
        if s == "(":
            self.take()
            # a parenthesised negative literal, as in (-1.000000000000000D+00)
            if self.peek()[1] == "-" and self.toks[self.k + 1][0] == "num" and self.toks[self.k + 2][1] == ")":
                self.take()
                lit = self.take()[1]
                self.take(")")
                return ("(-%s)" % lit, "0D0")
            v = self.expr()
            self.take(")")
            return v
        if kind == "name":
            self.take()
            if s == "CI":
                return ("0D0", "1D0")
            if s in ("DCONJG", "CONJG"):
                self.take("(")
                v = self.expr()
                self.take(")")
                return self.temp(v[0], "-(%s)" % v[1])
            idx = None
            if self.peek()[1] == "(":
                self.take()
                depth, parts = 1, []
                while True:
                    t = self.take()[1]
                    if t == "(":
                        depth += 1
                    elif t == ")":
                        depth -= 1
                        if depth == 0:
                            break
                    parts.append(t)
                idx = "".join(parts)
            return self.resolve(s, idx)
        raise ValueError("unexpected token %r" % s)

    def neg(self, v):
        return self.temp("-(%s)" % v[0], "-(%s)" % v[1])

    def add(self, a, b, op):
        return self.temp("%s %s %s" % (a[0], op, b[0]), "%s %s %s" % (a[1], op, b[1]))

    def mul(self, a, b):
        ar, ai = a
        br, bi = b
        return self.temp("%s*%s - %s*%s" % (ar, br, ai, bi), "%s*%s + %s*%s" % (ar, bi, ai, br))


def wrap(stmt, indent=6):
    """Fixed form, 72 columns."""
    s = stmt.strip()
    width = 72 - indent
    lines = [" " * indent + s[:width]]
    s = s[width:]
    while s:
        lines.append("     $ " + s[:65])
        s = s[65:]
    return lines

"""Screen A: complex Fortran expressions written as real arithmetic on separate real and imaginary parts.

The lane routines keep real and imaginary parts in separate arrays, so that four lanes fill one AVX2 register. Each
complex operation is written out the way GCC lowers it for Fortran (tree-complex.cc, -fcx-fortran-rules), so that each
lane computes the same values in the same order as the scalar code. A part that GCC knows to be zero (the imaginary
part of a real constant or a real variable, the real part of CI) is dropped as GCC drops it:
  a + b, a - b   parts added only where both are not known to be zero; a known-zero part takes the other one (negated
                 for the second operand of a subtraction)
  a * b          real*real (ar*br, 0); real*imag (0, ar*bi); imag*imag (-(ai*bi), 0); real*any (ar*br, ar*bi);
                 imag*any (-(ai*bi), ai*br); any*any (ar*br - ai*bi, ar*bi + ai*br)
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


def is_zero(lit):
    return float(lit.replace("D", "E")) == 0.0


class Compiler:
    """resolve(name, index text) -> (re, im) strings for a variable reference, or raises.
    Emitted statements go to self.code; temporaries are named <prefix>R<n>, <prefix>I<n>."""

    def __init__(self, resolve, prefix="Q"):
        self.resolve, self.prefix, self.code, self.n = resolve, prefix, [], 0

    def temp(self, re_, im_):
        """Store a value with both parts in temporaries; known-zero parts stay None."""
        self.n += 1
        r = i = None
        if re_ is not None:
            r = "%sR%d" % (self.prefix, self.n)
            self.code.append("%s = %s" % (r, re_))
        if im_ is not None:
            i = "%sI%d" % (self.prefix, self.n)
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
            return (None if is_zero(a) else a, None if is_zero(b) else b)
        if kind == "num":
            self.take()
            return (None if is_zero(s) else s, None)
        if s == "(":
            self.take()
            # a parenthesised negative literal, as in (-1.000000000000000D+00)
            if self.peek()[1] == "-" and self.toks[self.k + 1][0] == "num" and self.toks[self.k + 2][1] == ")":
                self.take()
                lit = self.take()[1]
                self.take(")")
                return ("(-%s)" % lit, None) if not is_zero(lit) else (None, None)
            v = self.expr()
            self.take(")")
            return v
        if kind == "name":
            self.take()
            if s == "CI":
                return (None, "1D0")
            if s in ("DCONJG", "CONJG"):
                self.take("(")
                v = self.expr()
                self.take(")")
                return self.temp(v[0], None if v[1] is None else "-(%s)" % v[1])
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
        return self.temp(None if v[0] is None else "-(%s)" % v[0], None if v[1] is None else "-(%s)" % v[1])

    def add(self, a, b, op):
        def part(x, y):
            if x is None and y is None:
                return None
            if y is None:
                return x
            if x is None:
                return y if op == "+" else "-(%s)" % y
            return "%s %s %s" % (x, op, y)
        return self.temp(part(a[0], b[0]), part(a[1], b[1]))

    def mul(self, a, b):
        ar, ai = a
        br, bi = b
        if (ar is None and ai is None) or (br is None and bi is None):
            return (None, None)
        if ai is None and bi is None:                       # real * real
            return self.temp("%s*%s" % (ar, br), None)
        if ai is None and br is None:                       # real * imag
            return self.temp(None, "%s*%s" % (ar, bi))
        if ar is None and bi is None:                       # imag * real
            return self.temp(None, "%s*%s" % (ai, br))
        if ar is None and br is None:                       # imag * imag
            return self.temp("-(%s*%s)" % (ai, bi), None)
        if ai is None:                                      # real * any
            return self.temp("%s*%s" % (ar, br), "%s*%s" % (ar, bi))
        if bi is None:                                      # any * real
            return self.temp("%s*%s" % (ar, br), "%s*%s" % (ai, br))
        if ar is None:                                      # imag * any
            return self.temp("-(%s*%s)" % (ai, bi), "%s*%s" % (ai, br))
        if br is None:                                      # any * imag
            return self.temp("-(%s*%s)" % (ai, bi), "%s*%s" % (ar, bi))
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

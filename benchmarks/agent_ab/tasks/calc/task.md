Write a calculator. It reads statements from standard input, one per line, and answers each on standard output.

- `name = expr` stores a value and prints nothing. `expr` alone prints its value. A name is an ASCII letter or `_`, followed by ASCII letters, digits or `_`. An integer is one or more ASCII digits.
- Values are signed 64-bit integers. The operators, loosest first: `+` `-` (left to right); `*` `/` `%` (left to right); unary `-`; `^` (power, right to left). So `-2^2` is -4 and `2^3^2` is 512. The right side of `^` may start with a unary `-`, as in `2^-1`. There are parentheses.
- `/` rounds toward zero, and `%` goes with it: `a == (a / b) * b + a % b`.
- Spaces and tabs may surround any token. `#` starts a comment that ends with the line. A line with nothing else on it prints nothing.
- A line that fails prints exactly one of these and changes no variable:
  - `error: syntax` when it is not a statement as described, whatever else is wrong with it;
  - `error: undefined NAME` for a name without a value;
  - `error: division by zero` for `/` or `%` by 0;
  - `error: exponent` when the exponent is negative;
  - `error: overflow` when an integer, or the exact result of an operation, does not fit in 64 bits. The integer in `-9223372036854775808` does not fit.
- Except for syntax, the first error counts in the order of evaluation: left operand, right operand, then the operator.
- Every line is answered quickly, `1^1000000000000000000` too. Parentheses may be nested 100 deep.

For example, `x = 7`, `-x / 2`, `y + 1/0` and `(3` print `-3`, `error: undefined y` and `error: syntax`.

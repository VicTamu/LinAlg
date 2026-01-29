# Linear Algebra Calculator (Flask + SymPy)

Simple web UI (HTML/CSS/JS) with a Python backend (Flask + SymPy) that performs a wide range of linear algebra calculations:

- Regular arithmetic calculator (safe, SymPy-based)
- a+bi mode in calculator (auto-detects "Simplify to a+bi Form: ...")
- Polynomial mode: simplify/factor polynomials and solve polynomial equations
- RREF, solve linear systems, consistency and general solution
- Rank, nullity, determinant, inverse
- Column space, null space, basis of span, linear dependence
- Matrix multiplication, apply transforms y = A x
- Standard matrix from images of basis vectors
- Nonsingular characterizations (det ≠ 0, rank full, trivial nullspace)
- Characteristic polynomial, eigenspace basis
- Coordinate transforms between standard and a given basis

## Requirements
- Python 3.10+

## Setup (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

Open your browser to http://127.0.0.1:5000/

## Input formats
- Matrices: JSON-style, e.g. `[[1,2],[3,4]]`
- Vectors: JSON-style, e.g. `[1,2,3]`
- Lists of vectors: `[[1,0],[0,1]]`
- Eigenvalue λ: number or simple expression, e.g. `2` or `sqrt(2)`

## Notes
- Calculations use SymPy for exact arithmetic where possible.
- The UI includes example inputs for each operation; click "Fill Example".
- In the Basic Calculator, choose "a+bi form", or paste: `Simplify to a+bi Form: ((6 - (sqrt -18))/3)`
- For polynomial equations, pick "Polynomial" mode. Example: `x^2 - 5x + 6 = 0` (var defaults to `x`, or specify a variable in the small field).


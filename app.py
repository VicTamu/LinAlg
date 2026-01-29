from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple, Union
import re

from flask import Flask, jsonify, render_template, request
from sympy import (
	Rational,
	Symbol,
	Matrix,
	eye,
	sympify,
	I,
	simplify,
	Eq,
	Poly,
	factor,
)
from sympy.matrices.common import NonInvertibleMatrixError


app = Flask(__name__, static_folder="static", template_folder="templates")


# ---------- Helpers ----------

NumberLike = Union[int, float, str]
List2D = List[List[NumberLike]]


def _to_sympy_scalar(x: NumberLike):
	"""
	Convert input to a SymPy number conservatively:
	- Strings are parsed with sympify (safe arithmetic and standard functions).
	- Floats/ints are converted directly.
	"""
	if isinstance(x, (int, float)):
		return Rational(x) if isinstance(x, int) else sympify(x, rational=True)
	if isinstance(x, str):
		return sympify(x, rational=True)
	return sympify(x, rational=True)


def to_matrix(data: List2D) -> Matrix:
	if not isinstance(data, list) or (len(data) > 0 and not isinstance(data[0], list)):
		raise ValueError("Matrix must be a list of row lists, e.g. [[1,2],[3,4]]")
	rows = []
	for row in data:
		rows.append([_to_sympy_scalar(val) for val in row])
	return Matrix(rows)


def to_vector(data: List[NumberLike]) -> Matrix:
	if not isinstance(data, list):
		raise ValueError("Vector must be a list, e.g. [1,2,3]")
	return Matrix([[_to_sympy_scalar(v)] for v in data])


def matrix_to_list(m: Matrix) -> List[List[str]]:
	return [[str(el) for el in m.row(i)] for i in range(m.rows)]


def vector_to_list(v: Matrix) -> List[str]:
	if v.cols != 1:
		raise ValueError("Expected a column vector")
	return [str(v[i, 0]) for i in range(v.rows)]


def column_vectors_to_list(vecs: List[Matrix]) -> List[List[str]]:
	return [vector_to_list(v) for v in vecs]


def ensure_same_height(vectors: List[Matrix]) -> None:
	if not vectors:
		return
	h = vectors[0].rows
	if any(v.rows != h or v.cols != 1 for v in vectors):
		raise ValueError("All vectors must be column vectors of the same dimension")


def _preprocess_calc_expression(expr: str) -> Tuple[str, bool, bool]:
	"""
	Preprocess casual user expressions:
	- Detect 'Simplify to a+bi Form:' prefix (case-insensitive)
	- Detect 'Polynomial:' or 'Solve Polynomial:' prefix (case-insensitive)
	- Replace '^' with '**'
	- Convert 'sqrt -18' to 'sqrt(-18)' (when parentheses are missing)
	Returns (clean_expr, want_a_plus_bi, want_polynomial)
	"""
	if not isinstance(expr, str):
		return "", False, False
	text = expr.strip()
	want_abi = False
	want_poly = False
	m = re.match(r"^\s*simplify\s+to\s+a\+?b?i\s+form\s*:\s*(.+)$", text, flags=re.I)
	if m:
		text = m.group(1).strip()
		want_abi = True
	else:
		m2 = re.match(r"^\s*(?:solve\s+)?polynomial(?:\s*mode)?\s*:\s*(.+)$", text, flags=re.I)
		if m2:
			text = m2.group(1).strip()
			want_poly = True
	# caret to exponent
	text = re.sub(r"\^", "**", text)
	# sqrt <arg>  → sqrt(<arg>) when no '(' immediately after sqrt
	def _sqrt_repl(match: re.Match) -> str:
		arg = match.group(1)
		return f"sqrt({arg})"
	text = re.sub(r"\bsqrt\s+(?!\()([\-+]?\d+(?:\.\d+)?)", _sqrt_repl, text, flags=re.I)
	return text, want_abi, want_poly


# ---------- Routes ----------


@app.get("/")
def index():
	return render_template("index.html")


@app.post("/api/calc")
def basic_calc():
	data = request.get_json(force=True, silent=True) or {}
	expr = data.get("expression", "")
	mode = data.get("mode", "standard")
	if not isinstance(expr, str) or not expr.strip():
		return jsonify({"error": "Provide 'expression' string"}), 400
	try:
		clean_expr, want_abi_from_text, want_poly_from_text = _preprocess_calc_expression(expr)
		want_abi = (mode == "a_plus_bi") or want_abi_from_text
		want_poly = (mode == "polynomial") or want_poly_from_text
		# Evaluate expression safely with sympy; allow 'i' as imaginary unit.
		local_symbols = {"i": I}

		if want_poly:
			# Support equations like "x^2-5x+6=0" or plain expressions like "x^2-5x+6"
			var_name = data.get("var", None)
			if "=" in clean_expr:
				left_str, right_str = clean_expr.split("=", 1)
				left = sympify(left_str, locals=local_symbols, rational=True)
				right = sympify(right_str, locals=local_symbols, rational=True)
				expr_poly = left - right
				is_equation = True
			else:
				expr_poly = sympify(clean_expr, locals=local_symbols, rational=True)
				is_equation = False

			if var_name and isinstance(var_name, str) and var_name.strip():
				var_sym = Symbol(var_name.strip())
			else:
				syms = list(expr_poly.free_symbols)
				var_sym = sorted(syms, key=lambda s: s.name)[0] if syms else Symbol("x")

			try:
				P = Poly(expr_poly, var_sym)
			except Exception:
				simp_expr = simplify(expr_poly)
				return jsonify(
					{
						"mode": "polynomial",
						"note": "Expression is not a univariate polynomial in the chosen variable.",
						"variable": str(var_sym),
						"simplified": str(simp_expr),
					}
				)

			deg = P.degree()
			coeffs = [str(c) for c in P.all_coeffs()]
			expd = P.as_expr().expand()
			fact = factor(P.as_expr())
			roots_dict = P.roots()  # exact roots with multiplicities
			roots_exact = [{"root": str(r), "multiplicity": int(m)} for r, m in roots_dict.items()]
			roots_approx = []
			for r, m in roots_dict.items():
				r_eval = r.evalf()
				re, im = r_eval.as_real_imag()
				roots_approx.append(
					{
						"root": str(r_eval),
						"a": float(re) if re.is_real else str(re),
						"b": float(im) if im.is_real else str(im),
						"multiplicity": int(m),
					}
				)
			return jsonify(
				{
					"mode": "polynomial",
					"variable": str(var_sym),
					"is_equation": bool(is_equation),
					"degree": int(deg),
					"coefficients": coeffs,
					"expanded": str(expd),
					"factored": str(fact),
					"roots_exact": roots_exact,
					"roots_approx": roots_approx,
				}
			)

		exact = sympify(clean_expr, locals=local_symbols, rational=True)
		if want_abi:
			simp = simplify(exact).expand(complex=True)
			real_part, imag_part = simp.as_real_imag()
			real_eval = real_part.evalf()
			imag_eval = imag_part.evalf()
			return jsonify(
				{
					"mode": "a_plus_bi",
					"exact": str(simp),
					"a": str(real_part),
					"b": str(imag_part),
					"approx": {
						"a": float(real_eval) if real_eval.is_real else str(real_eval),
						"b": float(imag_eval) if imag_eval.is_real else str(imag_eval),
					},
				}
			)
		else:
			numeric = exact.evalf()
			return jsonify(
				{
					"mode": "standard",
					"exact": str(exact),
					"approx": float(numeric) if numeric.is_real else str(numeric),
				}
			)
	except Exception as e:
		return jsonify({"error": f"Failed to evaluate expression: {e}"}), 400


@app.post("/api/compute")
def compute():
	data = request.get_json(force=True, silent=True) or {}
	op = data.get("operation")
	if not op:
		return jsonify({"error": "Missing 'operation'"}), 400

	try:
		if op == "rref":
			A = to_matrix(data["A"])
			rref_matrix, pivots = A.rref()
			return jsonify(
				{"rref": matrix_to_list(rref_matrix), "pivot_columns": list(pivots)}
			)

		if op == "solve_ax_b":
			A = to_matrix(data["A"])
			b = to_vector(data["b"])
			try:
				particular, params = A.gauss_jordan_solve(b)
				param_symbols = [str(p) for p in params] if params else []
				free_dirs: List[List[str]] = []
				if params:
					# Free directions are the columns of the special solutions
					# Extract from solution: x = particular + sum(param_i * direction_i)
					# SymPy represents solution as a linear combination internally;
					# we can recover directions by substituting param basis vectors.
					for i, p in enumerate(params):
						sub_map = {q: (1 if i2 == i else 0) for i2, q in enumerate(params)}
						d_i = (particular.xreplace({p: 0 for p in params}))  # base
						# Get direction by diff wrt param p: substitute p=1, others 0 and subtract base
						dir_vec = (particular.xreplace(sub_map)) - d_i
						free_dirs.append(vector_to_list(dir_vec))
				return jsonify(
					{
						"consistent": True,
						"particular": vector_to_list(particular),
						"parameters": param_symbols,
						"free_directions": free_dirs,
					}
				)
			except ValueError:
				return jsonify({"consistent": False, "reason": "No solution"}), 200

		if op == "consistency_and_general_solution":
			A = to_matrix(data["A"])
			b = to_vector(data["b"])
			aug = A.row_join(b)
			rref_matrix, pivots = aug.rref()
			# Check inconsistency: row of form [0 ... 0 | nonzero]
			inconsistent = False
			for i in range(rref_matrix.rows):
				if all(rref_matrix[i, j] == 0 for j in range(A.cols)) and rref_matrix[
					i, A.cols
				] != 0:
					inconsistent = True
					break
			if inconsistent:
				return jsonify(
					{
						"consistent": False,
						"rref_augmented": matrix_to_list(rref_matrix),
						"pivot_columns": list(pivots),
					}
				)
			# If consistent, return a general solution using gauss_jordan_solve
			try:
				particular, params = A.gauss_jordan_solve(b)
				param_symbols = [str(p) for p in params] if params else []
				free_dirs: List[List[str]] = []
				if params:
					for i, p in enumerate(params):
						sub_map = {q: (1 if i2 == i else 0) for i2, q in enumerate(params)}
						base = particular.xreplace({q: 0 for q in params})
						dir_vec = (particular.xreplace(sub_map)) - base
						free_dirs.append(vector_to_list(dir_vec))
				return jsonify(
					{
						"consistent": True,
						"rref_augmented": matrix_to_list(rref_matrix),
						"pivot_columns": list(pivots),
						"particular": vector_to_list(particular),
						"parameters": param_symbols,
						"free_directions": free_dirs,
					}
				)
			except ValueError:
				# This should not happen since we already checked consistency, but handle anyway
				return jsonify({"consistent": False, "reason": "No solution"}), 200

		if op == "rank_nullity":
			A = to_matrix(data["A"])
			r = A.rank()
			nullity = A.cols - r
			return jsonify({"rank": int(r), "nullity": int(nullity)})

		if op == "determinant":
			A = to_matrix(data["A"])
			return jsonify({"determinant": str(A.det())})

		if op == "inverse":
			A = to_matrix(data["A"])
			try:
				A_inv = A.inv()
			except NonInvertibleMatrixError:
				return jsonify({"invertible": False})
			return jsonify({"invertible": True, "inverse": matrix_to_list(A_inv)})

		if op == "column_and_null_space":
			A = to_matrix(data["A"])
			colspace = A.columnspace()
			nullspace = A.nullspace()
			return jsonify(
				{
					"column_space_basis": column_vectors_to_list(colspace),
					"null_space_basis": column_vectors_to_list(nullspace),
				}
			)

		if op == "basis_of_span":
			# vectors: list of vectors (each a list)
			vecs = [to_vector(v) for v in data["vectors"]]
			ensure_same_height(vecs)
			if vecs:
				A = Matrix.hstack(*vecs)
			else:
				A = Matrix.zeros(0, 0)
			basis = A.columnspace()
			return jsonify(
				{"basis": column_vectors_to_list(basis), "dimension": len(basis)}
			)

		if op == "linear_dependence":
			vecs = [to_vector(v) for v in data["vectors"]]
			ensure_same_height(vecs)
			if not vecs:
				return jsonify({"dependent": False, "reason": "Empty set"}), 200
			A = Matrix.hstack(*vecs)
			dependent = A.rank() < A.cols
			return jsonify({"dependent": bool(dependent)})

		if op == "multiply":
			A = to_matrix(data["A"])
			B = to_matrix(data["B"])
			P = A * B
			return jsonify({"product": matrix_to_list(P)})

		if op == "apply_transform":
			A = to_matrix(data["A"])
			x = to_vector(data["x"])
			y = A * x
			return jsonify({"y": vector_to_list(y)})

		if op == "standard_matrix_from_images":
			# images: list of vectors; columns of A
			imgs = [to_vector(v) for v in data["images"]]
			ensure_same_height(imgs)
			if not imgs:
				return jsonify({"error": "Provide non-empty 'images' list"}), 400
			A = Matrix.hstack(*imgs)
			return jsonify({"A": matrix_to_list(A)})

		if op == "nonsingular_characterizations":
			A = to_matrix(data["A"])
			n = A.cols
			r = A.rank()
			det_val = A.det() if A.rows == A.cols else 0
			invertible = A.rows == A.cols and det_val != 0
			null_dim = n - r
			return jsonify(
				{
					"invertible": bool(invertible),
					"determinant_nonzero": bool(det_val != 0) if A.rows == A.cols else False,
					"rank_full": bool(r == n),
					"nullspace_trivial": bool(null_dim == 0),
					"rank": int(r),
					"nullity": int(null_dim),
				}
			)

		if op == "characteristic_polynomial":
			A = to_matrix(data["A"])
			lmbda = Symbol("λ")
			char = A.charpoly(lmbda)
			return jsonify(
				{
					"characteristic_polynomial": str(char.as_expr()),
					"coefficients": [str(c) for c in char.all_coeffs()],
				}
			)

		if op == "eigenspace_basis":
			A = to_matrix(data["A"])
			lmbda = _to_sympy_scalar(data["lambda"])
			B = A - lmbda * eye(A.rows)
			E = B.nullspace()
			return jsonify({"eigenspace_basis": column_vectors_to_list(E)})

		if op == "solve_homogeneous":
			# Solve Ax = 0; return parametric vector form via nullspace basis
			A = to_matrix(data["A"])
			null_basis = A.nullspace()
			return jsonify({"basis": column_vectors_to_list(null_basis)})

		if op == "coords_to_standard":
			# Given basis matrix B (columns are basis vectors), and coordinates c, return x = B*c
			B = to_matrix(data["B"])
			c = to_vector(data["coords"])
			x = B * c
			return jsonify({"x": vector_to_list(x)})

		if op == "standard_to_coords":
			# Given basis matrix B and vector x, find coordinates c s.t. B*c = x
			B = to_matrix(data["B"])
			x = to_vector(data["x"])
			try:
				c, params = B.gauss_jordan_solve(x)
			except ValueError:
				return jsonify({"error": "No solution for given basis and vector"}), 400
			if params:
				return jsonify(
					{
						"unique": False,
						"coordinates": vector_to_list(c),
						"parameters": [str(p) for p in params],
					}
				)
			return jsonify({"unique": True, "coordinates": vector_to_list(c)})

		if op == "rank_and_nullspace_and_colspace":
			A = to_matrix(data["A"])
			r = A.rank()
			null_basis = A.nullspace()
			col_basis = A.columnspace()
			return jsonify(
				{
					"rank": int(r),
					"null_space_basis": column_vectors_to_list(null_basis),
					"column_space_basis": column_vectors_to_list(col_basis),
				}
			)

		# Fallback
		return jsonify({"error": f"Unknown operation: {op}"}), 400

	except KeyError as e:
		return jsonify({"error": f"Missing field: {e}"}), 400
	except Exception as e:
		return jsonify({"error": str(e)}), 400


if __name__ == "__main__":
	app.run(host="127.0.0.1", port=5000, debug=True)


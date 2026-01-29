window.LA = (() => {
	const $ = (id) => document.getElementById(id);
	const API_BASE = (typeof window !== 'undefined' && window.LA_API_BASE) ? window.LA_API_BASE : '';

	const FIELDS_BY_OP = {
		rref: ["A"],
		solve_ax_b: ["A", "b"],
		consistency_and_general_solution: ["A", "b"],
		rank_nullity: ["A"],
		determinant: ["A"],
		inverse: ["A"],
		column_and_null_space: ["A"],
		basis_of_span: ["vectors"],
		linear_dependence: ["vectors"],
		multiply: ["A", "B"],
		apply_transform: ["A", "x"],
		standard_matrix_from_images: ["images"],
		nonsingular_characterizations: ["A"],
		characteristic_polynomial: ["A"],
		eigenspace_basis: ["A", "lambda"],
		solve_homogeneous: ["A"],
		coords_to_standard: ["B", "coords"],
		standard_to_coords: ["B", "x"],
		rank_and_nullspace_and_colspace: ["A"],
	};

	const EXAMPLES = {
		rref: { A: [[1, 2, -1], [2, 4, -2], [0, 1, 3]] },
		solve_ax_b: { A: [[2, 1], [1, -1]], b: [3, 1] },
		consistency_and_general_solution: { A: [[1, 2, -1], [2, 4, -2], [0, 1, 3]], b: [1, 2, 3] },
		rank_nullity: { A: [[1, 2, 3], [2, 4, 6]] },
		determinant: { A: [[1, 2], [3, 4]] },
		inverse: { A: [[1, 2], [3, 5]] },
		column_and_null_space: { A: [[1, 2, 3], [2, 4, 6], [1, 1, 1]] },
		basis_of_span: { vectors: [[1,0,0], [0,1,0], [1,1,0]] },
		linear_dependence: { vectors: [[1,2], [2,4]] },
		multiply: { A: [[1,2,3],[4,5,6]], B: [[1,0],[0,1],[1,1]] },
		apply_transform: { A: [[2,0],[0,3]], x: [1,2] },
		standard_matrix_from_images: { images: [[1,0], [0,1]] },
		nonsingular_characterizations: { A: [[1,0],[0,1]] },
		characteristic_polynomial: { A: [[2,1],[0,3]] },
		eigenspace_basis: { A: [[2,0],[0,3]], lambda: 3 },
		solve_homogeneous: { A: [[1,2,3],[2,4,6]] },
		coords_to_standard: { B: [[1,0],[1,1]], coords: [3,-2] },
		standard_to_coords: { B: [[1,0],[1,1]], x: [5,2] },
		rank_and_nullspace_and_colspace: { A: [[1,2,3],[2,4,6],[1,1,1]] },
	};

	function setVisibleFields(op) {
		const needed = new Set(FIELDS_BY_OP[op] || []);
		document.querySelectorAll('#inputs .field').forEach((el) => {
			const key = el.getAttribute('data-field');
			el.style.display = needed.has(key) ? 'block' : 'none';
		});
	}

	function parseJSONField(id) {
		const text = $(id).value.trim();
		if (!text) return null;
		try {
			return JSON.parse(text);
		} catch (e) {
			throw new Error(`Invalid JSON in ${id}: ${e.message}`);
		}
	}

	function fillExample() {
		const op = $('op-select').value;
		const eg = EXAMPLES[op];
		if (!eg) return;
		Object.entries(eg).forEach(([k, v]) => {
			const el = $(k);
			if (!el) return;
			if (typeof v === 'number' || typeof v === 'string') {
				el.value = String(v);
			} else {
				el.value = JSON.stringify(v);
			}
		});
	}

	async function postJSON(url, payload) {
		const res = await fetch(API_BASE + url, {
			method: 'POST',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(payload),
		});
		const data = await res.json();
		if (!res.ok) throw new Error(data.error || 'Request failed');
		return data;
	}

	function pretty(obj) {
		return JSON.stringify(obj, null, 2);
	}

	function collectPayload(op) {
		const keys = FIELDS_BY_OP[op] || [];
		const payload = { operation: op };
		for (const k of keys) {
			if (k === 'lambda') {
				payload[k] = $('lambda').value.trim();
			} else {
				const parsed = parseJSONField(k);
				if (parsed !== null) payload[k] = parsed;
			}
		}
		return payload;
	}

	function bindCalc() {
		const modeEl = $('calc-mode');
		const varEl = $('calc-var');

		function toggleVar() {
			varEl.style.display = modeEl.value === 'polynomial' ? 'inline-block' : 'none';
		}
		modeEl.addEventListener('change', toggleVar);
		toggleVar();

		$('calc-run').addEventListener('click', async () => {
			const expr = $('calc-input').value.trim();
			const mode = modeEl.value;
			const variable = varEl.value.trim();
			$('calc-output').textContent = 'Running...';
			try {
				const payload = { expression: expr, mode };
				if (mode === 'polynomial' && variable) payload.var = variable;
				const data = await postJSON('/api/calc', payload);
				$('calc-output').textContent = pretty(data);
			} catch (e) {
				$('calc-output').textContent = `Error: ${e.message}`;
			}
		});
	}

	function bindOps() {
		const select = $('op-select');
		select.addEventListener('change', () => {
			setVisibleFields(select.value);
			$('op-output').textContent = '';
		});
		setVisibleFields(select.value);

		$('op-fill-example').addEventListener('click', () => fillExample());

		$('op-run').addEventListener('click', async () => {
			const op = select.value;
			let payload;
			$('op-output').textContent = 'Running...';
			try {
				payload = collectPayload(op);
			} catch (e) {
				$('op-output').textContent = `Error: ${e.message}`;
				return;
			}
			try {
				const data = await postJSON('/api/compute', payload);
				$('op-output').textContent = pretty(data);
			} catch (e) {
				$('op-output').textContent = `Error: ${e.message}`;
			}
		});
	}

	function init() {
		bindCalc();
		bindOps();
	}

	return { init };
})();


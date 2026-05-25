"""Flask app: supplier subset optimiser."""

import os

from flask import Flask, jsonify, render_template, request

from solver import SolveResult, parse_suppliers, solve

app = Flask(__name__)


def _result_payload(result: SolveResult) -> dict:
    return {
        "success": result.success,
        "message": result.message,
        "selected": [
            {
                "name": s.name,
                "price": s.price,
                "delivery_days": s.delivery_days,
                "quality_score": s.quality_score,
            }
            for s in result.selected
        ],
        "total_cost": round(result.total_cost, 2),
        "avg_quality": round(result.avg_quality, 2),
        "max_delivery": result.max_delivery,
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/solve", methods=["POST"])
def api_solve():
    data = request.get_json(silent=True) or {}
    try:
        budget = float(data.get("budget", 0))
        min_avg_quality = float(data.get("min_avg_quality", 0))
        max_delivery_days = int(data.get("max_delivery_days", 0))
        suppliers = parse_suppliers(data.get("suppliers", []))
    except (TypeError, ValueError) as exc:
        return jsonify({"success": False, "message": f"Invalid input: {exc}"}), 400

    result = solve(suppliers, budget, min_avg_quality, max_delivery_days)
    status = 200 if result.success else 422
    return jsonify(_result_payload(result)), status


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=os.environ.get("FLASK_DEBUG") == "1")

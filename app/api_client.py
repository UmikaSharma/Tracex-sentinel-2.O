"""
TraceX Sentinel 2.0 — FastAPI Backend Client.
Decouples UI views from HTTP networking, handling timeouts, connection failures,
and response serialization cleanly.
"""

from datetime import datetime
from typing import Any, Dict, List, Optional
import requests

from app.config import API_BASE_URL, API_TIMEOUT_SECONDS, SCORING_TIMEOUT_SECONDS


class TraceXAPIClient:
    """Client for interacting with the TraceX Sentinel FastAPI backend."""

    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url.rstrip("/")

    def _get(self, endpoint: str, params: Optional[Dict[str, Any]] = None, timeout: float = API_TIMEOUT_SECONDS) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            resp = requests.get(url, params=params, timeout=timeout)
            if resp.status_code == 200:
                return {"success": True, "data": resp.json(), "status_code": resp.status_code, "error": None}
            return {
                "success": False,
                "data": None,
                "status_code": resp.status_code,
                "error": resp.json().get("detail", f"HTTP {resp.status_code}") if resp.headers.get("content-type", "").startswith("application/json") else resp.text,
            }
        except requests.exceptions.ConnectionError:
            return {"success": False, "data": None, "status_code": 0, "error": f"Cannot connect to backend at {self.base_url}. Ensure FastAPI is running."}
        except requests.exceptions.Timeout:
            return {"success": False, "data": None, "status_code": 408, "error": f"Request to {endpoint} timed out after {timeout}s."}
        except Exception as e:
            return {"success": False, "data": None, "status_code": 500, "error": str(e)}

    def _post(self, endpoint: str, json_data: Dict[str, Any], timeout: float = API_TIMEOUT_SECONDS) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            resp = requests.post(url, json=json_data, timeout=timeout)
            if resp.status_code in (200, 201):
                return {"success": True, "data": resp.json(), "status_code": resp.status_code, "error": None}
            detail = resp.json().get("detail", f"HTTP {resp.status_code}") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            return {"success": False, "data": None, "status_code": resp.status_code, "error": detail}
        except requests.exceptions.ConnectionError:
            return {"success": False, "data": None, "status_code": 0, "error": f"Cannot connect to backend at {self.base_url}."}
        except requests.exceptions.Timeout:
            return {"success": False, "data": None, "status_code": 408, "error": f"Request timed out after {timeout}s."}
        except Exception as e:
            return {"success": False, "data": None, "status_code": 500, "error": str(e)}

    def _patch(self, endpoint: str, json_data: Dict[str, Any], timeout: float = API_TIMEOUT_SECONDS) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            resp = requests.patch(url, json=json_data, timeout=timeout)
            if resp.status_code == 200:
                return {"success": True, "data": resp.json(), "status_code": resp.status_code, "error": None}
            detail = resp.json().get("detail", f"HTTP {resp.status_code}") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            return {"success": False, "data": None, "status_code": resp.status_code, "error": detail}
        except requests.exceptions.ConnectionError:
            return {"success": False, "data": None, "status_code": 0, "error": f"Cannot connect to backend at {self.base_url}."}
        except requests.exceptions.Timeout:
            return {"success": False, "data": None, "status_code": 408, "error": f"Request timed out after {timeout}s."}
        except Exception as e:
            return {"success": False, "data": None, "status_code": 500, "error": str(e)}

    def _delete(self, endpoint: str, timeout: float = API_TIMEOUT_SECONDS) -> Dict[str, Any]:
        url = f"{self.base_url}{endpoint}"
        try:
            resp = requests.delete(url, timeout=timeout)
            if resp.status_code == 200:
                return {"success": True, "data": resp.json(), "status_code": resp.status_code, "error": None}
            detail = resp.json().get("detail", f"HTTP {resp.status_code}") if resp.headers.get("content-type", "").startswith("application/json") else resp.text
            return {"success": False, "data": None, "status_code": resp.status_code, "error": detail}
        except requests.exceptions.ConnectionError:
            return {"success": False, "data": None, "status_code": 0, "error": f"Cannot connect to backend at {self.base_url}."}
        except Exception as e:
            return {"success": False, "data": None, "status_code": 500, "error": str(e)}

    # ─── Health Checks ────────────────────────────────────────────────────────
    def check_health(self) -> Dict[str, Any]:
        """Verify API and PostgreSQL connectivity."""
        api_res = self._get("/health", timeout=3.0)
        if not api_res["success"]:
            return {
                "online": False,
                "api_status": "offline",
                "db_status": "unknown",
                "version": "unknown",
                "error": api_res["error"],
            }
        
        db_res = self._get("/health/database", timeout=3.0)
        return {
            "online": True,
            "api_status": "healthy",
            "db_status": "connected" if db_res["success"] else "disconnected",
            "version": api_res["data"].get("version", "2.0.0"),
            "error": db_res["error"] if not db_res["success"] else None,
        }

    # ─── Transactions Endpoints ───────────────────────────────────────────────
    def list_transactions(self, skip: int = 0, limit: int = 50) -> Dict[str, Any]:
        """Fetch paginated transactions from GET /transactions."""
        return self._get("/transactions", params={"skip": skip, "limit": limit})

    def get_transaction(self, transaction_id: str) -> Dict[str, Any]:
        """Fetch single transaction by ID from GET /transactions/{id}."""
        return self._get(f"/transactions/{transaction_id}")

    def create_transaction(self, tx_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create new transaction via POST /transactions."""
        return self._post("/transactions", json_data=tx_data)

    def delete_transaction(self, transaction_id: str) -> Dict[str, Any]:
        """Delete transaction via DELETE /transactions/{id}."""
        return self._delete(f"/transactions/{transaction_id}")

    def score_transaction(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """
        Submit transaction for live AML risk assessment via POST /transactions/score.
        Uses extended timeout to accommodate multi-model parallel inference and TreeSHAP calculations.
        """
        # Ensure timestamp is ISO formatted string
        ts = payload.get("timestamp")
        if isinstance(ts, datetime):
            payload["timestamp"] = ts.isoformat()
        return self._post("/transactions/score", json_data=payload, timeout=SCORING_TIMEOUT_SECONDS)

    # ─── Alerts Endpoints ─────────────────────────────────────────────────────
    def list_alerts(self, skip: int = 0, limit: int = 50, review_status: Optional[str] = None) -> Dict[str, Any]:
        """Fetch persisted alerts from GET /transactions/alerts."""
        params = {"skip": skip, "limit": limit}
        if review_status and review_status.upper() != "ALL":
            params["review_status"] = review_status.upper()
        return self._get("/transactions/alerts", params=params)

    def get_alert(self, alert_id: str) -> Dict[str, Any]:
        """Fetch single alert by ID from GET /transactions/alerts/{alert_id}."""
        return self._get(f"/transactions/alerts/{alert_id}")

    def update_alert_status(self, alert_id: str, new_status: str) -> Dict[str, Any]:
        """
        Update alert review status via PATCH /transactions/alerts/{alert_id}/status.
        Supported statuses: PENDING, REVIEWED, ESCALATED, DISMISSED.
        """
        return self._patch(
            f"/transactions/alerts/{alert_id}/status",
            json_data={"review_status": new_status.upper()},
        )


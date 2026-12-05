import math
import json
import hashlib
import hmac
import re
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, Optional

def _to_decimal(value: Any) -> Decimal:
    """Converts input to Decimal for high-precision financial math."""
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def _calculate_ml_fees(price: Decimal, is_premium: bool) -> Dict[str, Decimal]:
    """Calculates Mercado Livre marketplace commissions and fixed fees."""
    # Standard ML Brazil rates: Classic ~11.5%, Premium ~16.5% (varies by category)
    rate = Decimal("0.165") if is_premium else Decimal("0.115")
    commission = (price * rate).quantize(Decimal("0.01"))
    
    # Fixed fee of R$ 6.00 for items under R$ 79.00
    fixed_fee = Decimal("6.00") if price < Decimal("79.00") else Decimal("0.00")
    
    return {"commission": commission, "fixed_fee": fixed_fee, "total_ml_fee": commission + fixed_fee}

def _calculate_taxes(price: Decimal, regime: str) -> Decimal:
    """Estimates tax burden based on Brazilian tax regimes."""
    # Simplified average effective rates for e-commerce
    rates = {
        "simples_nacional": Decimal("0.06"),  # Annex I, Tier 1
        "lucro_presumido": Decimal("0.155"), # IRPJ/CSLL/PIS/COFINS/ICMS
        "mei": Decimal("0.00")               # Fixed monthly DAS
    }
    return (price * rates.get(regime, Decimal("0.06"))).quantize(Decimal("0.01"))

def _estimate_shipping(price: Decimal, mode: str, weight_kg: float = 1.0) -> Decimal:
    """Estimates shipping costs considering Mercado Envios subsidies."""
    # Base shipping table simulation (simplified)
    base_cost = Decimal("24.90") if weight_kg < 2 else Decimal("39.90")
    
    # ML offers 50% subsidy for items > R$ 79 for reputable sellers
    subsidy_factor = Decimal("0.50") if price >= Decimal("79.00") else Decimal("0.00")
    
    if mode == "me2_full":
        return (base_cost * (Decimal("1.0") - subsidy_factor)).quantize(Decimal("0.01"))
    elif mode == "flex":
        # Flex usually has a fixed reimbursement to the carrier
        return Decimal("15.90")
    return base_cost

async def _call_ml_api(endpoint: str, token: str, method: str = "GET", data: dict = None) -> dict:
    """Optional helper for live ML API synchronization."""
    try:
        import httpx
        async with httpx.AsyncClient() as client:
            headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
            url = f"https://api.mercadolibre.com{endpoint}"
            resp = await client.request(method, url, headers=headers, json=data, timeout=10.0)
            return resp.json()
    except ImportError:
        return {"error": "httpx_not_installed", "context": "offline_mode"}

def execute_action(action: str, payload: dict, tenant_ctx: dict) -> dict:
    """
    Core engine for Mercado Livre profitability arbitrage.
    Reconciles logistics subsidies, marketplace fees, and tax deductions.
    """
    if not isinstance(payload, dict):
        raise ValueError("Payload must be a dictionary")

    listing_id = payload.get("listing_id", "UNKNOWN")
    sale_price = _to_decimal(payload.get("sale_price", 0))
    cost_price = _to_decimal(payload.get("cost_price", 0))
    tax_regime = payload.get("tax_regime", "simples_nacional")
    is_premium = payload.get("is_premium_listing", True)
    shipping_mode = payload.get("shipping_mode", "me2_full")

    if action == "calculate_net_margin_per_listing":
        ml_fees = _calculate_ml_fees(sale_price, is_premium)
        taxes = _calculate_taxes(sale_price, tax_regime)
        shipping = _estimate_shipping(sale_price, shipping_mode)
        
        total_costs = cost_price + ml_fees["total_ml_fee"] + taxes + shipping
        net_profit = sale_price - total_costs
        margin_pct = (net_profit / sale_price) if sale_price > 0 else Decimal("0")

        return {
            "listing_id": listing_id,
            "status": "success",
            "analysis": {
                "sale_price": float(sale_price),
                "breakdown": {
                    "marketplace_fees": float(ml_fees["total_ml_fee"]),
                    "shipping_cost": float(shipping),
                    "taxes": float(taxes),
                    "product_cost": float(cost_price)
                },
                "net_profit": float(net_profit),
                "margin_percentage": float(margin_pct.quantize(Decimal("0.0001"))),
                "is_profitable": net_profit > 0,
                "recommendation": "maintain" if margin_pct > 0.1 else "optimize_costs"
            }
        }

    elif action == "trigger_repricing_floor_adjustment":
        target_margin = _to_decimal(payload.get("target_margin_percentage", 0.15))
        # Iterative solver for floor price (Price = (Cost + Shipping + FixedFee) / (1 - FeeRate - TaxRate - TargetMargin))
        fee_rate = Decimal("0.165") if is_premium else Decimal("0.115")
        tax_rate = _calculate_taxes(Decimal("100"), tax_regime) / Decimal("100")
        
        # Initial guess assuming price > 79 (no fixed fee, with subsidy)
        shipping = _estimate_shipping(Decimal("100"), shipping_mode)
        denominator = (Decimal("1.0") - fee_rate - tax_rate - target_margin)
        floor_price = (cost_price + shipping) / denominator if denominator > 0 else Decimal("0")
        
        # Correction if floor price falls below 79 (adds fixed fee, removes subsidy)
        if floor_price < Decimal("79.00"):
            shipping_no_subsidy = _estimate_shipping(Decimal("50"), shipping_mode)
            floor_price = (cost_price + shipping_no_subsidy + Decimal("6.00")) / denominator

        return {
            "listing_id": listing_id,
            "target_margin": float(target_margin),
            "suggested_floor_price": float(floor_price.quantize(Decimal("0.01"))),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }

    elif action == "sync_shipping_subsidy_reconciliation":
        # Compares estimated vs actual shipping from ML Billing
        actual_shipping = _to_decimal(payload.get("actual_shipping_invoice", 0))
        estimated = _estimate_shipping(sale_price, shipping_mode)
        discrepancy = actual_shipping - estimated
        
        return {
            "listing_id": listing_id,
            "reconciliation_id": hashlib.sha256(f"{listing_id}{datetime.now()}".encode()).hexdigest()[:12],
            "estimated_shipping": float(estimated),
            "actual_shipping": float(actual_shipping),
            "discrepancy": float(discrepancy),
            "action_required": abs(discrepancy) > (estimated * Decimal("0.1"))
        }

    return {"error": "unsupported_action", "action": action}

def handle_webhook(event_type: str, payload: dict, tenant_ctx: dict) -> dict:
    """Handles Mercado Livre notifications for orders and listing changes."""
    # Verify HMAC if secret is provided in tenant_ctx
    secret = tenant_ctx.get("webhook_secret")
    if secret and "x-signature" in payload:
        expected = hmac.new(secret.encode(), json.dumps(payload).encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, payload.get("x-signature", "")):
            return {"handled": False, "reason": "invalid_signature"}

    if event_type in ["orders/v1", "orders/paid"]:
        # Trigger immediate margin reconciliation on sale
        resource_id = payload.get("resource", "").split("/")[-1]
        return {
            "handled": True,
            "event": event_type,
            "order_id": resource_id,
            "task": "margin_audit_queued",
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
    
    if event_type == "items":
        # Listing changed, recalculate repricing floor
        return {
            "handled": True,
            "event": "listing_update",
            "listing_id": payload.get("resource", "").split("/")[-1],
            "action": "recalculate_floor"
        }

    return {"handled": True, "event_type": event_type, "status": "ignored"}
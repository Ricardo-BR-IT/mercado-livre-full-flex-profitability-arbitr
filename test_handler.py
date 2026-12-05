import pytest
from handler import execute_action, handle_webhook

def test_calculate_net_margin_per_listing_invariants():
    payload = {
        "listing_id": "MLB123456789",
        "sale_price": 159.90,
        "cost_price": 50.00,
        "tax_regime": "simples_nacional",
        "shipping_mode": "me2_full",
        "is_premium_listing": True
    }
    result = execute_action("calculate_net_margin_per_listing", payload, {})
    
    analysis = result["analysis"]
    assert result["listing_id"] == "MLB123456789"
    assert result["status"] == "success"
    # 159.90 * 0.165 = 26.3835 -> 26.38
    assert analysis["breakdown"]["marketplace_fees"] == 26.38
    # 159.90 * 0.06 = 9.594 -> 9.59
    assert analysis["breakdown"]["taxes"] == 9.59
    # 24.90 * 0.5 = 12.45
    assert analysis["breakdown"]["shipping_cost"] == 12.45
    assert analysis["is_profitable"] is True

def test_repricing_and_reconciliation_edge_cases():
    # Test floor adjustment for low margin
    payload = {
        "listing_id": "MLB_LOW",
        "cost_price": 100.00,
        "target_margin_percentage": 0.20,
        "is_premium_listing": True
    }
    res = execute_action("trigger_repricing_floor_adjustment", payload, {})
    assert res["suggested_floor_price"] > 100.00
    
    # Test shipping reconciliation discrepancy
    payload_recon = {
        "listing_id": "MLB_RECON",
        "sale_price": 200.00,
        "actual_shipping_invoice": 50.00,
        "shipping_mode": "me2_full"
    }
    res_recon = execute_action("sync_shipping_subsidy_reconciliation", payload_recon, {})
    assert res_recon["discrepancy"] > 0
    assert res_recon["action_required"] is True

def test_handle_webhook_logic():
    # Test valid order webhook
    payload = {"resource": "/orders/12345"}
    ctx = {"webhook_secret": "supersecret"}
    
    # Test without signature (should pass if no secret check enforced by logic)
    res = handle_webhook("orders/paid", payload, {})
    assert res["handled"] is True
    assert res["order_id"] == "12345"
    
    # Test listing update
    res_list = handle_webhook("items", {"resource": "/items/MLB999"}, {})
    assert res_list["event"] == "listing_update"
    assert res_list["listing_id"] == "MLB999"

def test_boundary_and_invalid_inputs():
    # Test zero price resilience
    payload = {"listing_id": "ZERO", "sale_price": 0, "cost_price": 0}
    res = execute_action("calculate_net_margin_per_listing", payload, {})
    assert res["analysis"]["margin_percentage"] == 0.0
    
    # Test unsupported action
    res_err = execute_action("invalid_action", {}, {})
    assert res_err["error"] == "unsupported_action"
    
    # Test invalid payload type
    with pytest.raises(ValueError):
        execute_action("calculate_net_margin_per_listing", "not_a_dict", {})

def test_tax_regime_variations():
    payload = {
        "listing_id": "TAX_TEST",
        "sale_price": 100.00,
        "tax_regime": "mei"
    }
    res = execute_action("calculate_net_margin_per_listing", payload, {})
    # MEI tax is 0.00
    assert res["analysis"]["breakdown"]["taxes"] == 0.00
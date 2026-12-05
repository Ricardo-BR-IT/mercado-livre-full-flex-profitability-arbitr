# Mercado Livre Full-Flex Profitability Arbitrage Engine (MERCADOLIVRE)

Automates real-time net-margin calculation by reconciling Mercado Envios Full/Flex shipping subsidies against dynamic commission tiers and tax-regime specific deductions. Prevents 'hidden loss' by flagging listings where shipping costs and fixed-fee tiers erode profitability below a defined floor.

- **Live Cloud Console & OAuth Install:** https://www.cronorio.com.br/platform-hub/apps/mercadolivre/mercado-livre-full-flex-profitability-arbitr
- **REST Execution Endpoint:** `https://www.cronorio.com.br/platform-hub/api/mercadolivre/mercado-livre-full-flex-profitability-arbitr/execute`
- **Webhook Receiver:** `https://www.cronorio.com.br/platform-hub/webhooks/mercadolivre/mercado-livre-full-flex-profitability-arbitr`
- **Commercial License (Stripe / PIX):** https://www.cronorio.com.br/venture-studio/apps/mercado-livre-full-flex-profitability-arbitr/checkout.php?plan=Pro&amount=79

## Run Tests Locally
```bash
pytest test_handler.py -v
```

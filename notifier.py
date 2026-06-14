import httpx
import jinja2
from datetime import datetime


_DEFAULT_PAYLOAD = """{
  "event": "{{ event }}",
  "rule_id": {{ rule_id }},
  "metric_name": "{{ metric_name }}",
  "value": {{ value }},
  "threshold": {{ threshold }},
  "triggered_at": "{{ triggered_at }}"
}"""


def render_payload(template_str: str, ctx: dict) -> str:
    tmpl = jinja2.Template(template_str)
    return tmpl.render(**ctx)


def fire_webhook(notify_url: str, rule: dict, value: float, event: str = "alert.triggered") -> bool:
    ctx = {
        "event": event,
        "rule_id": rule["id"],
        "metric_name": rule["metric_name"],
        "value": value,
        "threshold": rule["threshold"],
        "triggered_at": datetime.utcnow().isoformat(),
    }
    template_str = rule.get("webhook_template") or _DEFAULT_PAYLOAD
    try:
        payload = render_payload(template_str, ctx)
        resp = httpx.post(
            notify_url,
            content=payload,
            headers={"Content-Type": "application/json"},
            timeout=10.0,
        )
        return resp.status_code < 400
    except Exception:
        return False
